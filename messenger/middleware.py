from django.conf import settings
from django.contrib.auth import get_user
from django.http import JsonResponse
from .permissions import can_manage
from .access import has_access

class UploadGateMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        room_upload = re.fullmatch(r'/rooms/([123])/messages/send/', request.path)
        if request.method == 'POST' and (request.path in ('/messages/send/', '/drive/upload/') or room_upload):
            user = get_user(request)
            room_allowed = room_upload and has_access(request, 'room' + room_upload[1], user=user)
            if not room_allowed and not user.is_authenticated:
                return JsonResponse({'error': '请先登录'}, status=401)
            if not room_allowed and not can_manage(user):
                return JsonResponse({'error': '请先解锁房间；云盘和私人助手仅管理员可修改'}, status=403)
            try:
                length = int(request.META.get('CONTENT_LENGTH') or 0)
            except ValueError:
                return JsonResponse({'error': '无效请求长度'}, status=400)
            if length > settings.MAX_REQUEST_SIZE:
                return JsonResponse({'error': '本次附件总大小不能超过 500 MB（以配置为准）'}, status=413)
        response = self.get_response(request)
        if not request.path.startswith('/static/'):
            response['Cache-Control'] = 'no-store, private'
        response['Content-Security-Policy'] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' blob:; connect-src 'self'; object-src 'none'; "
            "base-uri 'self'; frame-ancestors 'none'; form-action 'self'")
        return response
import re
