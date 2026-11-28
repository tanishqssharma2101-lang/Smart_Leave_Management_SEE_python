"""
NumPy Numerical Analytics Engine for LeaveFlow HR SaaS.
Provides descriptive leave statistics, employee utilization metrics,
and duration distribution analysis without external plotting dependencies.
"""

import numpy as np
from .models import EmployeeProfile, LeaveRequest


def get_leave_analytics():
    """
    Compute comprehensive leave metrics using NumPy arrays and statistical functions.
    Handles empty datasets safely with fallback defaults.
    """
    # 1. Approved Leave Duration Statistics
    approved_durations = list(
        LeaveRequest.objects.filter(status=LeaveRequest.STATUS_APPROVED).values_list('days', flat=True)
    )

    if approved_durations:
        dur_arr = np.array(approved_durations, dtype=float)
        duration_stats = {
            'count': int(dur_arr.size),
            'total_days': int(np.sum(dur_arr)),
            'mean': float(np.round(np.mean(dur_arr), 2)),
            'median': float(np.round(np.median(dur_arr), 2)),
            'std_dev': float(np.round(np.std(dur_arr), 2)),
            'min': int(np.min(dur_arr)),
            'max': int(np.max(dur_arr)),
            'p25': float(np.round(np.percentile(dur_arr, 25), 1)),
            'p75': float(np.round(np.percentile(dur_arr, 75), 1)),
            'has_data': True,
        }
    else:
        duration_stats = {
            'count': 0,
            'total_days': 0,
            'mean': 0.0,
            'median': 0.0,
            'std_dev': 0.0,
            'min': 0,
            'max': 0,
            'p25': 0.0,
            'p75': 0.0,
            'has_data': False,
        }

    # 2. Employee Utilization Metrics
    employee_profiles = EmployeeProfile.objects.filter(role=EmployeeProfile.ROLE_EMPLOYEE)
    used_list = list(employee_profiles.values_list('used_leave', flat=True))
    entitlement_list = list(employee_profiles.values_list('total_leave_entitlement', flat=True))

    if used_list and entitlement_list:
        used_arr = np.array(used_list, dtype=float)
        ent_arr = np.array(entitlement_list, dtype=float)
        total_used = int(np.sum(used_arr))
        total_entitlement = int(np.sum(ent_arr))
        utilization_rate = float(np.round((total_used / total_entitlement * 100), 1)) if total_entitlement > 0 else 0.0

        employee_stats = {
            'total_employees': int(used_arr.size),
            'total_used': total_used,
            'total_entitlement': total_entitlement,
            'mean_usage': float(np.round(np.mean(used_arr), 2)),
            'median_usage': float(np.round(np.median(used_arr), 2)),
            'std_usage': float(np.round(np.std(used_arr), 2)),
            'min_usage': int(np.min(used_arr)),
            'max_usage': int(np.max(used_arr)),
            'utilization_rate': utilization_rate,
            'has_data': True,
        }
    else:
        employee_stats = {
            'total_employees': 0,
            'total_used': 0,
            'total_entitlement': 0,
            'mean_usage': 0.0,
            'median_usage': 0.0,
            'std_usage': 0.0,
            'min_usage': 0,
            'max_usage': 0,
            'utilization_rate': 0.0,
            'has_data': False,
        }

    # 3. Duration Distribution Bins (1-2 days, 3-5 days, 6-10 days, 11+ days)
    distribution_bins = [
        {'label': '1 – 2 Days', 'count': 0, 'percentage': 0, 'range': '1-2'},
        {'label': '3 – 5 Days', 'count': 0, 'percentage': 0, 'range': '3-5'},
        {'label': '6 – 10 Days', 'count': 0, 'percentage': 0, 'range': '6-10'},
        {'label': '11+ Days', 'count': 0, 'percentage': 0, 'range': '11+'},
    ]

    if approved_durations:
        dur_arr = np.array(approved_durations, dtype=int)
        total_count = dur_arr.size
        # Vectorized boolean masks
        b1 = np.sum((dur_arr >= 1) & (dur_arr <= 2))
        b2 = np.sum((dur_arr >= 3) & (dur_arr <= 5))
        b3 = np.sum((dur_arr >= 6) & (dur_arr <= 10))
        b4 = np.sum(dur_arr >= 11)

        counts = [int(b1), int(b2), int(b3), int(b4)]
        for i, count in enumerate(counts):
            pct = round((count / total_count * 100), 1) if total_count > 0 else 0
            distribution_bins[i]['count'] = count
            distribution_bins[i]['percentage'] = pct

    # 4. Department-Level Metrics
    departments = list(employee_profiles.values_list('department', flat=True).distinct())
    dept_stats = []
    for dept in departments:
        dept_emps = employee_profiles.filter(department=dept)
        d_used = np.array(list(dept_emps.values_list('used_leave', flat=True)), dtype=float)
        d_ent = np.array(list(dept_emps.values_list('total_leave_entitlement', flat=True)), dtype=float)
        d_used_sum = int(np.sum(d_used)) if d_used.size > 0 else 0
        d_ent_sum = int(np.sum(d_ent)) if d_ent.size > 0 else 0
        rate = round((d_used_sum / d_ent_sum * 100), 1) if d_ent_sum > 0 else 0.0

        dept_stats.append({
            'department': dept,
            'employee_count': dept_emps.count(),
            'used_days': d_used_sum,
            'total_entitlement': d_ent_sum,
            'utilization_rate': rate,
            'avg_per_employee': float(np.round(np.mean(d_used), 1)) if d_used.size > 0 else 0.0,
        })

    return {
        'duration_stats': duration_stats,
        'employee_stats': employee_stats,
        'distribution_bins': distribution_bins,
        'department_stats': dept_stats,
    }
