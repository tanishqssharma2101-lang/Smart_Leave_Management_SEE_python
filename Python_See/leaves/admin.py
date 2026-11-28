from django.contrib import admin
from .models import EmployeeProfile, LeaveRequest


@admin.register(EmployeeProfile)
class EmployeeProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'leave_balance', 'failed_attempts', 'is_locked')
    list_filter = ('role', 'is_locked')
    search_fields = ('user__username', 'user__first_name', 'user__last_name')


@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
    list_display = ('user', 'from_date', 'to_date', 'days', 'status', 'created_at')
    list_filter = ('status', 'from_date')
    search_fields = ('user__username', 'reason')
