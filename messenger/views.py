import hashlib
import json
import logging
import mimetypes
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path
from urllib.parse import urlencode
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import SuspiciousFileOperation
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST
from .models import Attachment, Message, CloudFile
from .permissions import admin_required, can_manage
from .access import ROOMS, room_scope, workspace_required, has_access, verify_code, gate_url
from .storage import remove_owned_files, safe_path, thumbnail_path, write_upload

logger = logging.getLogger(__name__)

login_view = LoginView.as_view(template_name='registration/login.html', redirect_authenticated_user=True)


def query_messages(request):
    qs = Message.objects.filter(deleted_at__isnull=True, space=getattr(request, 'workspace', 'private'))
    query = request.GET.get('q', '').strip()[:200]
    if query:
        qs = qs.filter(Q(text__icontains=query) | Q(attachments__original_name__icontains=query)).distinct()
    day = request.GET.get('date', '')
    if day:
        try:
            selected = date.fromisoformat(day)
            start = timezone.make_aware(datetime.combine(selected, time.min))
            end = timezone.make_aware(datetime.combine(selected + timedelta(days=1), time.min))
        except (ValueError, OverflowError):
            return qs.none()
        qs = qs.filter(created_at__gte=start, created_at__lt=end)
    from django.db.models import Prefetch
    return qs.prefetch_related(Prefetch('attachments', queryset=Attachment.objects.select_related('cloud_file'))).order_by('-id')


def feed_context(request):
    page = Paginator(query_messages(request), 50).get_page(request.GET.get('page', 1))
    params = request.GET.copy()
    params.pop('page', None)
    base = params.urlencode()
    room_id = getattr(request, 'room_id', None)
    route = lambda name: reverse('room_' + name, args=[room_id]) if room_id else reverse(name)
    return {'messages_list': list(reversed(page.object_list)), 'page_obj': page,
            'filter_query': base, 'feed_base': route('feed'),
            'feed_url': route('feed') + ('?' + request.GET.urlencode() if request.GET else ''),
            'send_url': route('send'), 'archives_url': route('archives'),
            'is_room': bool(room_id), 'room_id': room_id,
            'workspace_title': ROOMS.get(room_id, '文件传输助手'),
            'can_manage': can_manage(request.user),
            'today': timezone.localdate(), 'query': request.GET.get('q', ''),
            'selected_date': request.GET.get('date', '')}


@require_GET
def index(request):
    if not can_manage(request.user):
        return redirect('drive')
    request.workspace = 'private'
    return render_chat(request)


def render_chat(request):
    context = feed_context(request)
    context.update({'max_upload_size': settings.MAX_UPLOAD_SIZE,
                    'max_upload_mb': settings.MAX_UPLOAD_SIZE // (1024 * 1024)})
    return render(request, 'messenger/index.html', context)


@workspace_required
@require_GET
def room(request, room_id):
    request.room_id = room_id
    return render_chat(request)


@workspace_required
@require_GET
def feed(request, room_id=None):
    request.room_id = room_id
    response = render(request, 'messenger/feed.html', feed_context(request))
    etag = '"' + hashlib.sha256(response.content).hexdigest() + '"'
    if request.headers.get('If-None-Match') == etag:
        response = HttpResponse(status=304)
    response['ETag'] = etag
    return response


@workspace_required
@require_GET
def archives(request, room_id=None):
    days = Message.objects.filter(space=request.workspace, deleted_at__isnull=True).annotate(day=TruncDate('created_at')).values('day').annotate(total=Count('id')).order_by('-day')[:365]
    return render(request, 'messenger/archives.html', {'days': days})


def device_name(request):
    raw_id = request.headers.get('X-Device-Id', '')
    try:
        device_id = str(uuid.UUID(raw_id))[:8]
    except (ValueError, AttributeError):
        if 'device_id' not in request.session:
            request.session['device_id'] = str(uuid.uuid4())[:8]
        device_id = request.session['device_id']
    agent = request.headers.get('User-Agent', '')
    kind = 'iPhone' if 'iPhone' in agent else 'iPad' if 'iPad' in agent else 'Android' if 'Android' in agent else 'Windows' if 'Windows' in agent else '浏览器'
    return f'{kind} · {device_id}'


@workspace_required
@require_POST
def send(request, room_id=None):
    return save_message(request, request.workspace)


def save_message(request, space, publish=False):
    saved = []
    try:
        text = request.POST.get('text', '')
        uploads = request.FILES.getlist('files')
        if publish and not uploads:
            return JsonResponse({'error': '请选择要发布的文件'}, status=400)
        if getattr(request, 'upload_too_large', False):
            return JsonResponse({'error': '附件超过配置的大小限制'}, status=413)
        if len(text) > 100000:
            return JsonResponse({'error': '文字不能超过 100000 字符'}, status=400)
        if not text.strip() and not uploads:
            return JsonResponse({'error': '请输入文字或选择文件'}, status=400)
        if sum(f.size for f in uploads) > settings.MAX_UPLOAD_SIZE:
            return JsonResponse({'error': '本次附件总大小超过限制，请分次发送'}, status=413)
        try:
            request_id = uuid.UUID(request.POST.get('request_id', ''))
        except ValueError:
            return JsonResponse({'error': '请求标识无效，请刷新页面'}, status=400)
        existing = Message.objects.filter(request_id=request_id).first()
        if existing:
            if existing.space != space:
                return JsonResponse({'error': '请求标识已使用，请刷新页面重试'}, status=409)
            if publish:
                for attachment in existing.attachments.all():
                    CloudFile.objects.get_or_create(attachment=attachment, defaults={'published_by': request.user})
            return JsonResponse({'id': existing.pk, 'duplicate': True})
        # File IO occurs before the short write transaction to avoid locking SQLite during uploads.
        for upload in uploads:
            saved.append(write_upload(upload))
        with transaction.atomic():
            message = Message.objects.create(space=space, message_type='file' if uploads else 'text',
                                             text=text, sender_device=device_name(request), request_id=request_id)
            Attachment.objects.bulk_create([Attachment(message=message, **metadata) for metadata in saved])
            if publish:
                CloudFile.objects.bulk_create([CloudFile(attachment=attachment, published_by=request.user) for attachment in message.attachments.all()])
        return JsonResponse({'id': message.pk}, status=201)
    except IntegrityError:
        for metadata in saved:
            remove_owned_files(Attachment(**metadata))
        existing = Message.objects.filter(request_id=request_id).first()
        if existing and existing.space == space:
            return JsonResponse({'id': existing.pk, 'duplicate': True})
        if existing:
            return JsonResponse({'error': '请求标识已使用，请刷新页面重试'}, status=409)
        raise
    except (OSError, ValueError):
        for metadata in saved:
            remove_owned_files(Attachment(**metadata))
        logger.exception('Upload failed')
        return JsonResponse({'error': '上传失败，请检查磁盘空间和目录权限后重试'}, status=400)
    except BaseException:
        for metadata in saved:
            remove_owned_files(Attachment(**metadata))
        raise
    finally:
        for upload in request.FILES.getlist('files'):
            upload.close()


@workspace_required
@require_POST
def delete(request, pk, room_id=None):
    if not can_manage(request.user):
        return JsonResponse({'error': '仅管理员可删除消息'}, status=403)
    message = get_object_or_404(Message, pk=pk, space=request.workspace, deleted_at__isnull=True)
    # Chat downloads stop immediately; an independently published cloud reference remains valid.
    message.deleted_at = timezone.now()
    message.save(update_fields=['deleted_at'])
    return HttpResponse(status=204)


def owned_attachment(message_id, pk, space='private'):
    # Chat attachment routes are administrator-only, independently of cloud publication.
    return get_object_or_404(Attachment, pk=pk, message_id=message_id, message__space=space, message__deleted_at__isnull=True)


@workspace_required
@require_GET
def download(request, message_id, pk, room_id=None):
    attachment = owned_attachment(message_id, pk, request.workspace)
    return attachment_download(attachment)


def attachment_download(attachment, filename=None):
    path = safe_path(attachment.stored_relative_path)
    try:
        response = FileResponse(path.open('rb'), as_attachment=True,
                                filename=filename or attachment.original_name, content_type='application/octet-stream')
    except (FileNotFoundError, IsADirectoryError):
        raise Http404('原文件在共享目录中已不存在')
    response['X-Content-SHA256'] = attachment.sha256
    return response


@workspace_required
@require_GET
def preview(request, message_id, pk, room_id=None):
    attachment = owned_attachment(message_id, pk, request.workspace)
    return attachment_preview(attachment)


def attachment_preview(attachment):
    if not attachment.has_thumbnail:
        raise Http404
    path = thumbnail_path(attachment.stored_relative_path)
    if path.is_symlink() or path.is_junction():
        raise SuspiciousFileOperation('Reparse point')
    try:
        return FileResponse(path.open('rb'), content_type='image/jpeg')
    except FileNotFoundError:
        raise Http404


@admin_required
@require_POST
def forward_to_drive(request, message_id, pk, room_id=None):
    space = room_scope(room_id) if room_id is not None else 'private'
    with transaction.atomic():
        # Obtain SQLite's write lock before checking state, serializing with delete/purge.
        if not Message.objects.filter(pk=message_id, space=space, deleted_at__isnull=True).update(deleted_at=None):
            raise Http404
        attachment = owned_attachment(message_id, pk, space)
        path = safe_path(attachment.stored_relative_path)
        if not path.is_file():
            return JsonResponse({'error': '原文件不存在，无法转发'}, status=404)
        entry, created = CloudFile.objects.get_or_create(attachment=attachment, defaults={'published_by': request.user})
    return JsonResponse({'id': entry.pk, 'created': created}, status=201 if created else 200)


def drive_context(request):
    files = CloudFile.objects.select_related('attachment')
    query = request.GET.get('q', '').strip()[:200]
    if query:
        files = files.filter(Q(name__icontains=query) | Q(attachment__original_name__icontains=query))
    page = Paginator(files, 50).get_page(request.GET.get('page', 1))
    return {'cloud_files': page.object_list, 'page_obj': page, 'query': query,
            'filter_query': urlencode({'q': query}),
            'feed_url': reverse('drive_feed') + ('?' + request.GET.urlencode() if request.GET else ''),
            'can_manage': can_manage(request.user), 'download_unlocked': has_access(request, 'drive')}


@require_GET
def drive(request):
    return render(request, 'messenger/drive.html', drive_context(request))


@require_GET
def drive_feed(request):
    response = render(request, 'messenger/drive_feed.html', drive_context(request))
    tag = '"' + hashlib.sha256(response.content).hexdigest() + '"'
    if request.headers.get('If-None-Match') == tag:
        response = HttpResponse(status=304)
    response['ETag'] = tag
    return response


@require_GET
def drive_download(request, pk):
    entry = get_object_or_404(CloudFile.objects.select_related('attachment'), pk=pk)
    if not has_access(request, 'drive'):
        return redirect(gate_url('drive', request.path))
    return attachment_download(entry.attachment, entry.display_name)


@require_GET
def drive_preview(request, pk):
    entry = get_object_or_404(CloudFile.objects.select_related('attachment'), pk=pk)
    if not has_access(request, 'drive'):
        return JsonResponse({'error': '请先解锁云盘下载'}, status=403)
    return attachment_preview(entry.attachment)


@admin_required
@require_POST
def drive_upload(request):
    return save_message(request, 'private', publish=True)


@admin_required
@require_POST
def drive_rename(request, pk):
    entry = get_object_or_404(CloudFile, pk=pk)
    name = request.POST.get('name', '').strip()
    if not name or len(name) > 240 or name in ('.', '..') or any(ord(c) < 32 or ord(c) == 127 or c in '/\\' for c in name):
        return JsonResponse({'error': '请输入有效文件名（最多240字符，不含路径或控制字符）'}, status=400)
    entry.name = name
    entry.save(update_fields=['name'])
    return JsonResponse({'name': entry.display_name})


@require_GET
def access_page(request, scope):
    return access_gate(request, scope)


def access_gate(request, scope):
    if request.method not in ('GET', 'POST'):
        return HttpResponse(status=405)
    if scope not in settings.GATE_HASHES:
        raise Http404
    target = request.POST.get('next', '') if request.method == 'POST' else request.GET.get('next', '')
    if not target.startswith('/') or target.startswith('//') or not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        target = reverse('drive') if scope == 'drive' else reverse('room', args=[int(scope[-1])])
    title = '解锁云盘下载' if scope == 'drive' else '进入' + ROOMS[int(scope[-1])]
    error, status = '', 200
    if has_access(request, scope):
        if request.method == 'POST' and request.headers.get('Accept') == 'application/json':
            return JsonResponse({'redirect': target})
        return redirect(target)
    if request.method == 'POST':
        error, status = verify_code(request, scope, request.POST.get('code', ''))
        if request.headers.get('Accept') == 'application/json':
            response = JsonResponse({'error': error} if error else {'redirect': target}, status=status)
            if status == 429:
                response['Retry-After'] = '300'
            return response
        if not error:
            return redirect(target)
    return render(request, 'messenger/access.html', {'scope': scope, 'gate_title': title, 'next': target, 'error': error}, status=status)


@require_POST
def lock_access(request, scope):
    if scope not in settings.GATE_HASHES:
        raise Http404
    grants = dict(request.session.get('access_grants', {}))
    grants.pop(scope, None)
    request.session['access_grants'] = grants
    return redirect('drive')


@admin_required
@require_POST
def unpublish(request, pk):
    entry = get_object_or_404(CloudFile, pk=pk)
    entry.delete()
    return HttpResponse(status=204)


@require_GET
def static_asset(request, asset):
    # Serve only a deliberately tiny public asset allowlist under DEBUG=False.
    allowed = {'app.css', 'drive.css', 'access.css', 'app.js', 'access.js', 'icon.svg', 'vendor/htmx.min.js'}
    if asset not in allowed:
        raise Http404
    path = settings.BASE_DIR / 'static' / asset
    response = FileResponse(path.open('rb'), content_type=mimetypes.guess_type(asset)[0] or 'application/octet-stream')
    response['Cache-Control'] = 'public, max-age=3600'
    return response


@require_GET
def manifest(request):
    return JsonResponse({'name': 'MXT NB!', 'short_name': 'MXT', 'lang': 'zh-CN',
                         'start_url': '/', 'scope': '/', 'display': 'standalone',
                         'background_color': '#f6f7fb', 'theme_color': '#5b5bd6',
                         'icons': [{'src': '/static/icon.svg', 'sizes': 'any', 'type': 'image/svg+xml'}]},
                        content_type='application/manifest+json')
