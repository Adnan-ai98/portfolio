"""Access control for the custom CMS at /admin-panel/."""

from functools import wraps

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def staff_required(view_func):
    """
    Allow only active staff users.

    * Anonymous users are redirected to the dashboard login page.
    * Authenticated non-staff users get HTTP 403 (no redirect loop).
    """

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
        if not (user.is_active and user.is_staff):
            raise PermissionDenied("Staff access required.")
        return view_func(request, *args, **kwargs)

    return _wrapped


class StaffRequiredMixin:
    """Class-based-view equivalent of :func:`staff_required`."""

    @classmethod
    def as_view(cls, **initkwargs):
        return staff_required(super().as_view(**initkwargs))
