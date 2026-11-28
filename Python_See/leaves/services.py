from datetime import timedelta
from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import ActivityLog, EmployeeProfile, LeaveRequest


def count_leave_days(from_date, to_date):
    """
    Count chargeable leave days between from_date and to_date inclusive, excluding Sundays.
    Saturdays count as leave days per hackathon specifications.
    """
    if to_date < from_date:
        return 0

    working_days = 0
    current = from_date
    while current <= to_date:
        # Python weekday(): Monday is 0 ... Sunday is 6.
        if current.weekday() != 6:
            working_days += 1
        current += timedelta(days=1)
    return working_days


def has_overlapping_leave(user, from_date, to_date, exclude_id=None):
    """Return True if user has any Pending or Approved request overlapping the given dates."""
    qs = LeaveRequest.objects.filter(
        user=user,
        status__in=[LeaveRequest.STATUS_PENDING, LeaveRequest.STATUS_APPROVED],
        from_date__lte=to_date,
        to_date__gte=from_date,
    )
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return qs.exists()


def validate_leave_request(user, from_date, to_date, reason, exclude_id=None):
    """
    Comprehensive backend validation for leave applications:
    1. Reason is mandatory
    2. Start date cannot be in the past
    3. End date cannot be earlier than start date
    4. Automatically calculate duration excluding Sundays
    5. Reject zero-day applications
    6. Prevent duplicate or overlapping applications
    7. Prevent exceeding remaining leave balance
    """
    if not (reason or '').strip():
        raise ValidationError('Reason for leave is mandatory.')

    today = timezone.localdate()
    if from_date < today:
        raise ValidationError('Leave start date cannot be in the past.')

    if to_date < from_date:
        raise ValidationError('Leave end date cannot be earlier than start date.')

    days = count_leave_days(from_date, to_date)
    if days == 0:
        raise ValidationError(
            'Leave application must include at least one chargeable day (Sundays are excluded).'
        )

    if has_overlapping_leave(user, from_date, to_date, exclude_id=exclude_id):
        raise ValidationError(
            'You already have a Pending or Approved leave request overlapping with these dates.'
        )

    profile = getattr(user, 'profile', None)
    if profile is not None:
        if days > profile.remaining_leave:
            raise ValidationError(
                f'Insufficient leave balance. You have {profile.remaining_leave} day(s) remaining, '
                f'but this application requires {days} day(s).'
            )

    return days


def create_leave_request(user, from_date, to_date, reason, description=''):
    """
    Validate and persist a new Pending leave request for an employee.
    CRITICAL: Does NOT deduct leave balance upon submission.
    """
    days = validate_leave_request(user, from_date, to_date, reason)
    leave_request = LeaveRequest.objects.create(
        user=user,
        from_date=from_date,
        to_date=to_date,
        reason=reason.strip(),
        description=(description or '').strip(),
        days=days,
        status=LeaveRequest.STATUS_PENDING,
    )

    ActivityLog.objects.create(
        actor=user,
        action='LEAVE_APPLIED',
        description=f"Submitted leave request #{leave_request.id:04d} for {days} day(s) ({from_date} to {to_date}).",
    )
    return leave_request


def approve_leave_request(request_id, manager_user, remarks=''):
    """
    Atomically approve a Pending leave request and deduct the employee's leave balance.
    Enforces concurrency lock and full re-validation of remaining balance.
    """
    with transaction.atomic():
        leave_request = LeaveRequest.objects.select_for_update().get(pk=request_id)

        if leave_request.status != LeaveRequest.STATUS_PENDING:
            raise ValidationError(f'Cannot approve request #{leave_request.id}: it is already {leave_request.status}.')

        profile = EmployeeProfile.objects.select_for_update().get(user=leave_request.user)

        # Re-check balance at approval time
        if leave_request.days > profile.remaining_leave:
            raise ValidationError(
                f'Approval failed: {leave_request.user.get_full_name() or leave_request.user.username} has '
                f'{profile.remaining_leave} day(s) remaining, but requested {leave_request.days} day(s).'
            )

        # Check for any conflicting approved request
        conflicting = LeaveRequest.objects.filter(
            user=leave_request.user,
            status=LeaveRequest.STATUS_APPROVED,
            from_date__lte=leave_request.to_date,
            to_date__gte=leave_request.from_date,
        ).exclude(pk=leave_request.pk).exists()

        if conflicting:
            raise ValidationError('Conflicting approved leave request exists for this employee in the same period.')

        # Deduct balance atomically
        profile.used_leave += leave_request.days
        profile.save(update_fields=['used_leave', 'updated_at'])

        leave_request.status = LeaveRequest.STATUS_APPROVED
        leave_request.manager_remarks = (remarks or '').strip()
        leave_request.reviewed_by = manager_user
        leave_request.reviewed_at = timezone.now()
        leave_request.save(update_fields=['status', 'manager_remarks', 'reviewed_by', 'reviewed_at', 'updated_at'])

        ActivityLog.objects.create(
            actor=manager_user,
            action='LEAVE_APPROVED',
            description=(
                f"Approved leave request #{leave_request.id:04d} for {leave_request.user.username} "
                f"({leave_request.days} days). Remarks: '{leave_request.manager_remarks or 'None'}'"
            ),
        )
        return leave_request


def reject_leave_request(request_id, manager_user, remarks):
    """
    Atomically reject a Pending leave request.
    Remarks are mandatory. Balance is NEVER deducted.
    """
    remarks_clean = (remarks or '').strip()
    if not remarks_clean:
        raise ValidationError('Rejection reason/remarks are mandatory.')

    with transaction.atomic():
        leave_request = LeaveRequest.objects.select_for_update().get(pk=request_id)

        if leave_request.status != LeaveRequest.STATUS_PENDING:
            raise ValidationError(f'Cannot reject request #{leave_request.id}: it is already {leave_request.status}.')

        leave_request.status = LeaveRequest.STATUS_REJECTED
        leave_request.manager_remarks = remarks_clean
        leave_request.reviewed_by = manager_user
        leave_request.reviewed_at = timezone.now()
        leave_request.save(update_fields=['status', 'manager_remarks', 'reviewed_by', 'reviewed_at', 'updated_at'])

        ActivityLog.objects.create(
            actor=manager_user,
            action='LEAVE_REJECTED',
            description=(
                f"Rejected leave request #{leave_request.id:04d} for {leave_request.user.username}. "
                f"Reason: '{remarks_clean}'"
            ),
        )
        return leave_request


def cancel_leave_request(request_id, user):
    """
    Atomically cancel a Pending leave request by the requesting employee.
    Does NOT affect leave balance.
    """
    with transaction.atomic():
        leave_request = LeaveRequest.objects.select_for_update().get(pk=request_id)

        if leave_request.user != user and not (hasattr(user, 'profile') and user.profile.is_manager):
            raise ValidationError('You do not have permission to cancel this leave request.')

        if leave_request.status != LeaveRequest.STATUS_PENDING:
            raise ValidationError('Only Pending leave requests can be cancelled.')

        leave_request.status = LeaveRequest.STATUS_CANCELLED
        leave_request.save(update_fields=['status', 'updated_at'])

        ActivityLog.objects.create(
            actor=user,
            action='LEAVE_CANCELLED',
            description=f"Cancelled leave request #{leave_request.id:04d} ({leave_request.days} days).",
        )
        return leave_request


def adjust_employee_entitlement(manager_user, profile_id, new_entitlement, reason):
    """
    Adjust an employee's annual leave entitlement.
    Enforces non-negative remaining balance and logs the action.
    """
    if not (reason or '').strip():
        raise ValidationError('A valid reason is required for balance adjustment.')

    if new_entitlement < 0:
        raise ValidationError('Entitlement cannot be negative.')

    with transaction.atomic():
        profile = EmployeeProfile.objects.select_for_update().get(pk=profile_id)

        if new_entitlement < profile.used_leave:
            raise ValidationError(
                f"Cannot reduce entitlement to {new_entitlement} days: employee has already used "
                f"{profile.used_leave} day(s), which would result in a negative remaining balance."
            )

        old_entitlement = profile.total_leave_entitlement
        profile.total_leave_entitlement = new_entitlement
        profile.save(update_fields=['total_leave_entitlement', 'updated_at'])

        ActivityLog.objects.create(
            actor=manager_user,
            action='ENTITLEMENT_ADJUSTED',
            description=(
                f"Adjusted leave entitlement for {profile.user.username} from {old_entitlement} to "
                f"{new_entitlement} days. Reason: {reason.strip()}"
            ),
        )
        return profile


def register_failed_login(username):
    """Increment failed login attempts for username and lock account after MAX_FAILED_ATTEMPTS."""
    max_attempts = getattr(settings, 'MAX_FAILED_ATTEMPTS', 3)
    user = User.objects.filter(username=username).first()
    if user is None:
        return None

    profile = getattr(user, 'profile', None)
    if profile is None:
        return None

    profile.failed_attempts += 1
    if profile.failed_attempts >= max_attempts:
        profile.is_locked = True
        ActivityLog.objects.create(
            actor=user,
            action='ACCOUNT_LOCKED',
            description=f"Account '{username}' locked after {profile.failed_attempts} consecutive failed login attempts.",
        )
    profile.save(update_fields=['failed_attempts', 'is_locked', 'updated_at'])
    return profile


def reset_failed_logins(user):
    """Reset failed_attempts and unlock state after a successful login."""
    profile = getattr(user, 'profile', None)
    if profile and (profile.failed_attempts > 0 or profile.is_locked):
        profile.failed_attempts = 0
        profile.is_locked = False
        profile.save(update_fields=['failed_attempts', 'is_locked', 'updated_at'])
