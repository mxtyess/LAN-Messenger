from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def can_manage(user):
    return user.is_authenticated and user.is_active and user.is_superuser


def admin_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not can_manage(request.user):
            raise PermissionDenied('仅管理员可使用文件传输助手或管理云盘')
        return view(request, *args, **kwargs)
    return wrapped
