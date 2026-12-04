from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*allowed_roles):
    """
    Server-side role guard.
    Ensures authenticated users have one of the allowed roles; otherwise raises
    PermissionDenied (HTTP 403) rather than relying on hidden UI buttons.
    """

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if request.user.role not in allowed_roles:
                raise PermissionDenied('You do not have permission to access this page.')
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
