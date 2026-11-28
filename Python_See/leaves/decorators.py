from functools import wraps
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden


def _role_required(role):
    """Restrict access to authenticated users whose profile matches the given role."""
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            profile = getattr(request.user, 'profile', None)
            if profile is None or profile.role != role:
                return HttpResponseForbidden('You do not have permission to access this page.')
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


employee_required = _role_required('EMPLOYEE')
manager_required = _role_required('MANAGER')
