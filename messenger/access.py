"""Independent, expiring session grants; short access codes never reach HTML/JS."""
import hashlib
import time
from functools import wraps
from urllib.parse import urlencode
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from .permissions import can_manage

ROOMS = {1: '一号房间', 2: '二号房间', 3: '三号房间'}


def room_scope(room_id):
    if room_id not in ROOMS:
        raise Http404
    return f'room{room_id}'


def gate_stamp(scope):
    return hashlib.sha256(settings.GATE_HASHES.get(scope, '').encode()).hexdigest()


def has_access(request, scope, user=None):
    if can_manage(user if user is not None else request.user):
        return True
    encoded = settings.GATE_HASHES.get(scope, '')
    grant = request.session.get('access_grants', {}).get(scope, {})
    return bool(encoded and grant.get('until', 0) > time.time() and grant.get('stamp') == gate_stamp(scope))


def verify_code(request, scope, code):
    # Single Waitress process: bounded Django local cache, IP per scope. Opening a
    # new browser/session cannot reset this five-minute failure window.
    bucket = 'gate:' + hashlib.sha256((request.META.get('REMOTE_ADDR', '') + ':' + scope).encode()).hexdigest()
    if cache.get(bucket, 0) >= 5:
        return '尝试次数过多，请在五分钟后重试。', 429
    encoded = settings.GATE_HASHES.get(scope, '')
    if len(code) > 128 or not encoded or not check_password(code, encoded):
        if not cache.add(bucket, 1, timeout=300):
            try:
                cache.incr(bucket)
            except ValueError:
                cache.add(bucket, 1, timeout=300)
        return '安全码不正确，请重试。', 400
    cache.delete(bucket)
    request.session.cycle_key()
    grants = dict(request.session.get('access_grants', {}))
    grants[scope] = {'until': time.time() + settings.GATE_TTL_SECONDS, 'stamp': gate_stamp(scope)}
    request.session['access_grants'] = grants
    return '', 200


def gate_url(scope, next_url=''):
    return reverse('access_gate', args=[scope]) + ('?' + urlencode({'next': next_url}) if next_url else '')


def workspace_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        room_id = kwargs.get('room_id')
        request.workspace = room_scope(room_id) if room_id is not None else 'private'
        if room_id is None:
            if not request.user.is_authenticated:
                return login_required(view)(request, *args, **kwargs)
            if not can_manage(request.user):
                raise PermissionDenied('私人文件传输助手仅管理员可访问')
        elif not has_access(request, request.workspace):
            if view.__name__ == 'room':
                return redirect(gate_url(request.workspace, request.path))
            return JsonResponse({'error': '请先输入该房间的安全码', 'gate_url': gate_url(request.workspace, reverse('room', args=[room_id]))}, status=403)
        return view(request, *args, **kwargs)
    return wrapped


def navigation(request):
    return {'room_navigation': [{'id': number, 'label': label, 'scope': f'room{number}',
                                'url': reverse('room', args=[number]),
                                'unlocked': has_access(request, f'room{number}')}
                               for number, label in ROOMS.items()],
            'is_manager': can_manage(request.user), 'drive_unlocked': has_access(request, 'drive')}
