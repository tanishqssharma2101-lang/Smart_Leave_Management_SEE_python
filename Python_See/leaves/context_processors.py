from .models import LeaveRequest


def leave_system_context(request):
    """Expose common context variables for UI header, sidebar, and notification badges."""
    context = {
        'APP_NAME': 'LeaveFlow',
        'APP_TAGLINE': 'Smart Leave Management',
    }
    if request.user.is_authenticated:
        profile = getattr(request.user, 'profile', None)
        context['user_profile'] = profile
        if profile and profile.is_manager:
            context['global_pending_count'] = LeaveRequest.objects.filter(
                status=LeaveRequest.STATUS_PENDING
            ).count()
        elif profile and profile.is_employee:
            context['global_pending_count'] = LeaveRequest.objects.filter(
                user=request.user,
                status=LeaveRequest.STATUS_PENDING,
            ).count()
    return context
