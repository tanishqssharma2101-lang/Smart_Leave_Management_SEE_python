from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from .analytics import get_leave_analytics
from .decorators import employee_required, manager_required
from .forms import (
    AdjustEntitlementForm,
    ApproveLeaveForm,
    EmployeeAddForm,
    EmployeeEditForm,
    LeaveRequestForm,
    LoginForm,
    RejectLeaveForm,
)
from .models import ActivityLog, EmployeeProfile, LeaveRequest
from .services import (
    adjust_employee_entitlement,
    approve_leave_request,
    cancel_leave_request,
    create_leave_request,
    register_failed_login,
    reject_leave_request,
    reset_failed_logins,
)


def login_view(request):
    """Render split-layout login page, enforce 3-attempt lockout, and route by role."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    form = LoginForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        username = form.cleaned_data['username'].strip()
        password = form.cleaned_data['password']

        target_user = User.objects.filter(username=username).first()
        target_profile = getattr(target_user, 'profile', None) if target_user else None

        if target_profile and target_profile.is_locked:
            messages.error(
                request,
                'Account is temporarily locked due to 3 consecutive failed login attempts. Please contact a manager.',
            )
            return render(request, 'leaves/login.html', {'form': form})

        user = authenticate(request, username=username, password=password)
        if user is not None:
            reset_failed_logins(user)
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_full_name() or user.username}!")
            return redirect('dashboard')

        # Authentication failed -> increment failed attempts
        updated_profile = register_failed_login(username)
        if updated_profile and updated_profile.is_locked:
            messages.error(
                request,
                'Account is temporarily locked due to 3 consecutive failed login attempts. Please contact a manager.',
            )
        else:
            remaining_attempts = max(0, 3 - (updated_profile.failed_attempts if updated_profile else 0))
            if remaining_attempts > 0 and updated_profile:
                messages.error(
                    request,
                    f'Invalid credentials. {remaining_attempts} attempt(s) remaining before account lockout.',
                )
            else:
                messages.error(request, 'Invalid username or password.')

    return render(request, 'leaves/login.html', {'form': form})


def logout_view(request):
    """End the current user session and redirect to the login page."""
    logout(request)
    messages.info(request, 'You have been successfully logged out.')
    return redirect('login')


@login_required
def dashboard_redirect(request):
    """Route authenticated users to their role-appropriate dashboard."""
    profile = getattr(request.user, 'profile', None)
    if profile and profile.is_manager:
        return redirect('manager_dashboard')
    return redirect('employee_dashboard')


# ==========================================
# EMPLOYEE WORKFLOWS
# ==========================================


@employee_required
def employee_dashboard(request):
    """Employee Overview: 6 key stats, quick apply action, and recent applications."""
    profile = request.user.profile
    leave_requests = LeaveRequest.objects.filter(user=request.user)

    pending_count = leave_requests.filter(status=LeaveRequest.STATUS_PENDING).count()
    approved_count = leave_requests.filter(status=LeaveRequest.STATUS_APPROVED).count()
    rejected_count = leave_requests.filter(status=LeaveRequest.STATUS_REJECTED).count()

    context = {
        'profile': profile,
        'total_entitlement': profile.total_leave_entitlement,
        'used_leave': profile.used_leave,
        'remaining_leave': profile.remaining_leave,
        'pending_count': pending_count,
        'approved_count': approved_count,
        'rejected_count': rejected_count,
        'recent_requests': leave_requests[:5],
    }
    return render(request, 'leaves/employee_dashboard.html', context)


@employee_required
def apply_leave(request):
    """Employee Leave Application form with full validation."""
    profile = request.user.profile
    if request.method == 'POST':
        form = LeaveRequestForm(request.POST, user=request.user)
        if form.is_valid():
            try:
                leave_request = create_leave_request(
                    user=request.user,
                    from_date=form.cleaned_data['from_date'],
                    to_date=form.cleaned_data['to_date'],
                    reason=form.cleaned_data['reason'],
                    description=form.cleaned_data.get('description', ''),
                )
                messages.success(
                    request,
                    f'Leave application submitted successfully! Reference #{leave_request.id:04d} for {leave_request.days} working day(s).',
                )
                return redirect('employee_requests')
            except ValidationError as exc:
                form.add_error(None, exc.message)
    else:
        form = LeaveRequestForm(user=request.user)

    return render(request, 'leaves/apply_leave.html', {
        'form': form,
        'profile': profile,
    })


@employee_required
def employee_requests(request):
    """View all leave applications with status filter tabs."""
    status_filter = request.GET.get('status', 'all').capitalize()
    valid_statuses = [
        LeaveRequest.STATUS_PENDING,
        LeaveRequest.STATUS_APPROVED,
        LeaveRequest.STATUS_REJECTED,
        LeaveRequest.STATUS_CANCELLED,
    ]

    requests_qs = LeaveRequest.objects.filter(user=request.user)
    if status_filter in valid_statuses:
        requests_qs = requests_qs.filter(status=status_filter)

    context = {
        'profile': request.user.profile,
        'requests': requests_qs,
        'current_filter': status_filter.lower(),
        'all_count': LeaveRequest.objects.filter(user=request.user).count(),
        'pending_count': LeaveRequest.objects.filter(user=request.user, status=LeaveRequest.STATUS_PENDING).count(),
        'approved_count': LeaveRequest.objects.filter(user=request.user, status=LeaveRequest.STATUS_APPROVED).count(),
        'rejected_count': LeaveRequest.objects.filter(user=request.user, status=LeaveRequest.STATUS_REJECTED).count(),
        'cancelled_count': LeaveRequest.objects.filter(user=request.user, status=LeaveRequest.STATUS_CANCELLED).count(),
    }
    return render(request, 'leaves/employee_requests.html', context)


@login_required
def leave_request_detail(request, pk):
    """View details of a leave request with audit remarks."""
    leave_request = get_object_or_404(LeaveRequest, pk=pk)

    # Permission check: employee can only see their own requests; manager can see all
    profile = getattr(request.user, 'profile', None)
    if profile and profile.is_employee and leave_request.user != request.user:
        return HttpResponseForbidden('You do not have permission to view this request.')

    return render(request, 'leaves/request_detail.html', {
        'leave_request': leave_request,
        'is_manager_viewer': profile.is_manager if profile else False,
    })


@employee_required
@require_POST
def cancel_leave_request_view(request, pk):
    """Cancel a pending leave application."""
    leave_request = get_object_or_404(LeaveRequest, pk=pk)
    try:
        cancel_leave_request(pk, request.user)
        messages.success(request, f'Leave request #{leave_request.id:04d} was successfully cancelled.')
    except ValidationError as exc:
        messages.error(request, exc.message)
    return redirect('employee_requests')


@employee_required
def employee_balance(request):
    """Employee Leave Balance breakdown page."""
    profile = request.user.profile
    approved_leaves = LeaveRequest.objects.filter(
        user=request.user,
        status=LeaveRequest.STATUS_APPROVED,
    )

    context = {
        'profile': profile,
        'total_entitlement': profile.total_leave_entitlement,
        'used_leave': profile.used_leave,
        'remaining_leave': profile.remaining_leave,
        'approved_leaves': approved_leaves,
    }
    return render(request, 'leaves/employee_balance.html', context)


@employee_required
def employee_profile_view(request):
    """Employee Profile information page."""
    profile = request.user.profile
    leave_counts = {
        'total': LeaveRequest.objects.filter(user=request.user).count(),
        'approved': LeaveRequest.objects.filter(user=request.user, status=LeaveRequest.STATUS_APPROVED).count(),
        'pending': LeaveRequest.objects.filter(user=request.user, status=LeaveRequest.STATUS_PENDING).count(),
    }
    return render(request, 'leaves/employee_profile.html', {
        'profile': profile,
        'leave_counts': leave_counts,
    })


# ==========================================
# MANAGER WORKFLOWS
# ==========================================


@manager_required
def manager_dashboard(request):
    """Manager Dashboard Overview: core statistics, pending approvals, and NumPy summary."""
    today = timezone.localdate()
    pending_requests = LeaveRequest.objects.filter(
        status=LeaveRequest.STATUS_PENDING
    ).select_related('user', 'user__profile')

    active_today_leaves = LeaveRequest.objects.filter(
        status=LeaveRequest.STATUS_APPROVED,
        from_date__lte=today,
        to_date__gte=today,
    ).select_related('user', 'user__profile')

    total_employees = EmployeeProfile.objects.filter(role=EmployeeProfile.ROLE_EMPLOYEE).count()
    approved_count = LeaveRequest.objects.filter(status=LeaveRequest.STATUS_APPROVED).count()
    rejected_count = LeaveRequest.objects.filter(status=LeaveRequest.STATUS_REJECTED).count()

    # NumPy analytics highlight
    analytics_data = get_leave_analytics()
    total_approved_days = analytics_data['duration_stats']['total_days']
    avg_approved_duration = analytics_data['duration_stats']['mean']

    recent_activities = ActivityLog.objects.all()[:6]

    context = {
        'total_employees': total_employees,
        'pending_count': pending_requests.count(),
        'approved_count': approved_count,
        'rejected_count': rejected_count,
        'on_leave_today_count': active_today_leaves.count(),
        'active_today_leaves': active_today_leaves,
        'total_approved_days': total_approved_days,
        'avg_approved_duration': avg_approved_duration,
        'pending_requests': pending_requests[:5],
        'recent_activities': recent_activities,
    }
    return render(request, 'leaves/manager_dashboard.html', context)


@manager_required
def manager_pending_requests(request):
    """Review all pending employee leave requests."""
    pending_requests = LeaveRequest.objects.filter(
        status=LeaveRequest.STATUS_PENDING
    ).select_related('user', 'user__profile')

    return render(request, 'leaves/manager_pending.html', {
        'pending_requests': pending_requests,
        'pending_count': pending_requests.count(),
    })


@manager_required
def manager_approve_request(request, pk):
    """Approve request workflow: review details, remaining balance, and input remarks."""
    leave_request = get_object_or_404(LeaveRequest, pk=pk)
    if leave_request.status != LeaveRequest.STATUS_PENDING:
        messages.warning(request, f'Request #{leave_request.id:04d} is already {leave_request.status}.')
        return redirect('manager_pending_requests')

    employee_profile = leave_request.employee

    if request.method == 'POST':
        form = ApproveLeaveForm(request.POST)
        if form.is_valid():
            remarks = form.cleaned_data['manager_remarks']
            try:
                approved_req = approve_leave_request(pk, request.user, remarks=remarks)
                messages.success(
                    request,
                    f'Successfully approved request #{approved_req.id:04d} for '
                    f'{approved_req.user.get_full_name() or approved_req.user.username} '
                    f'({approved_req.days} days deducted).',
                )
                return redirect('manager_pending_requests')
            except ValidationError as exc:
                messages.error(request, exc.message)
    else:
        form = ApproveLeaveForm()

    return render(request, 'leaves/manager_approve.html', {
        'leave_request': leave_request,
        'employee_profile': employee_profile,
        'form': form,
    })


@manager_required
def manager_reject_request(request, pk):
    """Reject request workflow: requires mandatory rejection remarks."""
    leave_request = get_object_or_404(LeaveRequest, pk=pk)
    if leave_request.status != LeaveRequest.STATUS_PENDING:
        messages.warning(request, f'Request #{leave_request.id:04d} is already {leave_request.status}.')
        return redirect('manager_pending_requests')

    employee_profile = leave_request.employee

    if request.method == 'POST':
        form = RejectLeaveForm(request.POST)
        if form.is_valid():
            remarks = form.cleaned_data['rejection_reason']
            try:
                rejected_req = reject_leave_request(pk, request.user, remarks=remarks)
                messages.info(
                    request,
                    f'Rejected request #{rejected_req.id:04d} for '
                    f'{rejected_req.user.get_full_name() or rejected_req.user.username}. Balance remains unchanged.',
                )
                return redirect('manager_pending_requests')
            except ValidationError as exc:
                messages.error(request, exc.message)
    else:
        form = RejectLeaveForm()

    return render(request, 'leaves/manager_reject.html', {
        'leave_request': leave_request,
        'employee_profile': employee_profile,
        'form': form,
    })


@manager_required
def manager_all_requests(request):
    """Searchable and filterable master table of all leave requests."""
    qs = LeaveRequest.objects.all().select_related('user', 'user__profile', 'reviewed_by')

    # Filters
    selected_employee = request.GET.get('employee', '').strip()
    selected_status = request.GET.get('status', '').strip()
    selected_dept = request.GET.get('department', '').strip()
    start_after = request.GET.get('from_date', '').strip()
    end_before = request.GET.get('to_date', '').strip()

    if selected_employee:
        qs = qs.filter(user__username=selected_employee)
    if selected_status:
        qs = qs.filter(status=selected_status)
    if selected_dept:
        qs = qs.filter(user__profile__department=selected_dept)
    if start_after:
        qs = qs.filter(from_date__gte=start_after)
    if end_before:
        qs = qs.filter(to_date__lte=end_before)

    employees = EmployeeProfile.objects.filter(role=EmployeeProfile.ROLE_EMPLOYEE).select_related('user')
    departments = EmployeeProfile.objects.values_list('department', flat=True).distinct()

    context = {
        'requests': qs,
        'employees': employees,
        'departments': departments,
        'selected_employee': selected_employee,
        'selected_status': selected_status,
        'selected_dept': selected_dept,
        'start_after': start_after,
        'end_before': end_before,
        'total_count': qs.count(),
    }
    return render(request, 'leaves/manager_all_requests.html', context)


@manager_required
def manager_employees(request):
    """Employee Management: view list, account status, and access management tools."""
    employees = EmployeeProfile.objects.filter(
        role=EmployeeProfile.ROLE_EMPLOYEE
    ).select_related('user').order_by('employee_id')

    return render(request, 'leaves/manager_employees.html', {
        'employees': employees,
        'total_count': employees.count(),
    })


@manager_required
def manager_employee_add(request):
    """Add a new employee to the organization."""
    if request.method == 'POST':
        form = EmployeeAddForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            first_name = form.cleaned_data['first_name']
            last_name = form.cleaned_data['last_name']
            email = form.cleaned_data['email']
            password = form.cleaned_data['password']
            emp_id = form.cleaned_data['employee_id']
            department = form.cleaned_data['department']
            entitlement = form.cleaned_data['total_leave_entitlement']

            with transaction.atomic():
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    first_name=first_name,
                    last_name=last_name,
                )
                EmployeeProfile.objects.create(
                    user=user,
                    role=EmployeeProfile.ROLE_EMPLOYEE,
                    employee_id=emp_id,
                    department=department,
                    total_leave_entitlement=entitlement,
                    used_leave=0,
                )
                ActivityLog.objects.create(
                    actor=request.user,
                    action='EMPLOYEE_CREATED',
                    description=f"Created new employee {first_name} {last_name} ({username}, {emp_id}).",
                )

            messages.success(request, f"Employee '{first_name} {last_name}' ({username}) created successfully!")
            return redirect('manager_employees')
    else:
        form = EmployeeAddForm()

    return render(request, 'leaves/manager_employee_add.html', {'form': form})


@manager_required
def manager_employee_detail(request, pk):
    """View full profile and leave history for an individual employee."""
    profile = get_object_or_404(EmployeeProfile, pk=pk)
    leave_requests = LeaveRequest.objects.filter(user=profile.user)

    context = {
        'target_profile': profile,
        'leave_requests': leave_requests,
        'total_requests': leave_requests.count(),
        'approved_count': leave_requests.filter(status=LeaveRequest.STATUS_APPROVED).count(),
        'pending_count': leave_requests.filter(status=LeaveRequest.STATUS_PENDING).count(),
        'rejected_count': leave_requests.filter(status=LeaveRequest.STATUS_REJECTED).count(),
    }
    return render(request, 'leaves/manager_employee_detail.html', context)


@manager_required
def manager_employee_edit(request, pk):
    """Edit employee details (name, email, department)."""
    profile = get_object_or_404(EmployeeProfile, pk=pk)
    target_user = profile.user

    if request.method == 'POST':
        form = EmployeeEditForm(request.POST)
        if form.is_valid():
            target_user.first_name = form.cleaned_data['first_name']
            target_user.last_name = form.cleaned_data['last_name']
            target_user.email = form.cleaned_data['email']
            target_user.save()

            profile.department = form.cleaned_data['department']
            profile.save(update_fields=['department', 'updated_at'])

            ActivityLog.objects.create(
                actor=request.user,
                action='EMPLOYEE_UPDATED',
                description=f"Updated profile details for {target_user.username}.",
            )
            messages.success(request, f"Profile updated for {target_user.get_full_name() or target_user.username}.")
            return redirect('manager_employees')
    else:
        initial = {
            'first_name': target_user.first_name,
            'last_name': target_user.last_name,
            'email': target_user.email,
            'department': profile.department,
        }
        form = EmployeeEditForm(initial=initial)

    return render(request, 'leaves/manager_employee_edit.html', {
        'form': form,
        'target_profile': profile,
    })


@manager_required
@require_POST
def manager_employee_toggle_lock(request, pk):
    """Activate/Deactivate (Lock/Unlock) an employee account."""
    profile = get_object_or_404(EmployeeProfile, pk=pk)
    profile.is_locked = not profile.is_locked
    if not profile.is_locked:
        profile.failed_attempts = 0
    profile.save(update_fields=['is_locked', 'failed_attempts', 'updated_at'])

    status_str = 'locked' if profile.is_locked else 'unlocked/activated'
    ActivityLog.objects.create(
        actor=request.user,
        action='ACCOUNT_STATUS_TOGGLED',
        description=f"Account for {profile.user.username} was {status_str}.",
    )
    messages.info(request, f"Account for {profile.user.username} is now {status_str}.")
    return redirect('manager_employees')


@manager_required
def manager_balances(request):
    """Leave Balances page: overview of all employee entitlements and usage."""
    employees = EmployeeProfile.objects.filter(
        role=EmployeeProfile.ROLE_EMPLOYEE
    ).select_related('user').order_by('employee_id')

    return render(request, 'leaves/manager_balances.html', {
        'employees': employees,
    })


@manager_required
def manager_adjust_balance(request, pk):
    """Controlled form for managers to adjust an employee's annual leave entitlement."""
    profile = get_object_or_404(EmployeeProfile, pk=pk)

    if request.method == 'POST':
        form = AdjustEntitlementForm(request.POST)
        if form.is_valid():
            new_entitlement = form.cleaned_data['total_leave_entitlement']
            reason = form.cleaned_data['reason']
            try:
                adjust_employee_entitlement(request.user, pk, new_entitlement, reason)
                messages.success(
                    request,
                    f"Successfully adjusted leave entitlement for {profile.user.username} to {new_entitlement} days.",
                )
                return redirect('manager_balances')
            except ValidationError as exc:
                form.add_error(None, exc.message)
    else:
        form = AdjustEntitlementForm(initial={
            'total_leave_entitlement': profile.total_leave_entitlement,
        })

    return render(request, 'leaves/manager_adjust_balance.html', {
        'target_profile': profile,
        'form': form,
    })


@manager_required
def manager_reports(request):
    """Reports and Analytics: rich NumPy calculations, distribution meter bars, and audit log."""
    analytics = get_leave_analytics()
    audit_logs = ActivityLog.objects.all()[:20]

    context = {
        'duration_stats': analytics['duration_stats'],
        'employee_stats': analytics['employee_stats'],
        'distribution_bins': analytics['distribution_bins'],
        'department_stats': analytics['department_stats'],
        'audit_logs': audit_logs,
    }
    return render(request, 'leaves/manager_reports.html', context)
