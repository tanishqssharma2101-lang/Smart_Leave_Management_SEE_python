from datetime import timedelta
from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class EmployeeProfile(models.Model):
    """Stores role, employee metadata, leave balances, and login-lockout state for a User."""

    ROLE_EMPLOYEE = 'EMPLOYEE'
    ROLE_MANAGER = 'MANAGER'
    ROLE_CHOICES = [
        (ROLE_EMPLOYEE, 'Employee'),
        (ROLE_MANAGER, 'Manager'),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default=ROLE_EMPLOYEE,
    )
    employee_id = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True,
    )
    department = models.CharField(
        max_length=100,
        default='Engineering',
    )
    total_leave_entitlement = models.PositiveIntegerField(
        default=getattr(settings, 'DEFAULT_LEAVE_BALANCE', 12),
        help_text='Annual leave entitlement in days (default: 12 days)',
    )
    used_leave = models.PositiveIntegerField(
        default=0,
        help_text='Approved leave days consumed',
    )
    failed_attempts = models.PositiveIntegerField(
        default=0,
        help_text='Consecutive failed login attempts',
    )
    is_locked = models.BooleanField(
        default=False,
        help_text='True if account is locked after consecutive failed logins',
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['employee_id', 'user__username']

    def __str__(self):
        emp_id = f" [{self.employee_id}]" if self.employee_id else ""
        return f"{self.user.get_full_name() or self.user.username}{emp_id} ({self.get_role_display()})"

    @property
    def remaining_leave(self):
        """Calculate currently available leave days."""
        return max(0, self.total_leave_entitlement - self.used_leave)

    @property
    def leave_balance(self):
        """Backwards-compatible alias for remaining leave days."""
        return self.remaining_leave

    @property
    def is_manager(self):
        """Return True when this profile belongs to a manager."""
        return self.role == self.ROLE_MANAGER

    @property
    def is_employee(self):
        """Return True when this profile belongs to an employee."""
        return self.role == self.ROLE_EMPLOYEE

    @property
    def full_name(self):
        """Return user full name or fallback to username."""
        return self.user.get_full_name() or self.user.username


class LeaveRequest(models.Model):
    """Represents a leave application submitted by an employee."""

    STATUS_PENDING = 'Pending'
    STATUS_APPROVED = 'Approved'
    STATUS_REJECTED = 'Rejected'
    STATUS_CANCELLED = 'Cancelled'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='leave_requests',
    )
    from_date = models.DateField(help_text='Leave start date (inclusive)')
    to_date = models.DateField(help_text='Leave end date (inclusive)')
    days = models.PositiveIntegerField(help_text='Chargeable working days (excluding Sundays)')
    reason = models.CharField(max_length=200, help_text='Brief reason for leave')
    description = models.TextField(blank=True, default='', help_text='Optional additional description')
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    manager_remarks = models.TextField(
        blank=True,
        default='',
        help_text='Remarks added by the reviewing manager upon approval or rejection',
    )
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_leave_requests',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"REQ-{self.id:04d}: {self.user.username} ({self.from_date} to {self.to_date}) - {self.status}"

    @property
    def start_date(self):
        return self.from_date

    @property
    def end_date(self):
        return self.to_date

    @property
    def leave_days(self):
        return self.days

    @property
    def submitted_at(self):
        return self.created_at

    @property
    def employee(self):
        return getattr(self.user, 'profile', None)

    @property
    def is_pending(self):
        return self.status == self.STATUS_PENDING

    @property
    def is_approved(self):
        return self.status == self.STATUS_APPROVED

    @property
    def is_rejected(self):
        return self.status == self.STATUS_REJECTED

    @property
    def is_cancelled(self):
        return self.status == self.STATUS_CANCELLED

    @property
    def is_active_today(self):
        """Return True if today's date falls within this approved leave request."""
        if self.status != self.STATUS_APPROVED:
            return False
        today = timezone.localdate()
        return self.from_date <= today <= self.to_date


class ActivityLog(models.Model):
    """Audit log of critical operations like approvals, rejections, cancellations, and balance changes."""

    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activity_logs',
    )
    action = models.CharField(max_length=100)
    description = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        actor_name = self.actor.username if self.actor else 'System'
        return f"[{self.timestamp.strftime('%Y-%m-%d %H:%M')}] {actor_name} - {self.action}"
