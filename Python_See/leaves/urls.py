from django.urls import path
from . import views

urlpatterns = [
    # Authentication & Root
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('', views.dashboard_redirect, name='dashboard'),

    # Employee Experience
    path('employee/dashboard/', views.employee_dashboard, name='employee_dashboard'),
    path('employee/apply/', views.apply_leave, name='apply_leave'),
    path('employee/requests/', views.employee_requests, name='employee_requests'),
    path('employee/requests/<int:pk>/', views.leave_request_detail, name='request_detail'),
    path('employee/requests/<int:pk>/cancel/', views.cancel_leave_request_view, name='cancel_leave_request'),
    path('employee/balance/', views.employee_balance, name='employee_balance'),
    path('employee/profile/', views.employee_profile_view, name='employee_profile'),

    # Manager Experience
    path('manager/dashboard/', views.manager_dashboard, name='manager_dashboard'),
    path('manager/pending/', views.manager_pending_requests, name='manager_pending_requests'),
    path('manager/requests/<int:pk>/approve/', views.manager_approve_request, name='manager_approve_request'),
    path('manager/requests/<int:pk>/reject/', views.manager_reject_request, name='manager_reject_request'),
    path('manager/all-requests/', views.manager_all_requests, name='manager_all_requests'),
    path('manager/employees/', views.manager_employees, name='manager_employees'),
    path('manager/employees/add/', views.manager_employee_add, name='manager_employee_add'),
    path('manager/employees/<int:pk>/', views.manager_employee_detail, name='manager_employee_detail'),
    path('manager/employees/<int:pk>/edit/', views.manager_employee_edit, name='manager_employee_edit'),
    path('manager/employees/<int:pk>/toggle-lock/', views.manager_employee_toggle_lock, name='manager_employee_toggle_lock'),
    path('manager/balances/', views.manager_balances, name='manager_balances'),
    path('manager/balances/<int:pk>/adjust/', views.manager_adjust_balance, name='manager_adjust_balance'),
    path('manager/reports/', views.manager_reports, name='manager_reports'),

    # Compatibility shortcuts
    path('approve/<int:pk>/', views.manager_approve_request, name='approve_leave_legacy'),
    path('reject/<int:pk>/', views.manager_reject_request, name='reject_leave_legacy'),
]
