# LeaveFlow – Smart Leave Management System
### Professional HR SaaS Leave Management Platform (40-Mark Python Django Hackathon Build)

**LeaveFlow** is a production-style, server-rendered Human Resources SaaS web application built with **Python**, **Django 4.2**, **NumPy**, **SQLite**, and **Custom CSS**. It digitizes and automates the entire employee leave request and manager approval lifecycle with atomic balance integrity, concurrency locking, and descriptive NumPy statistical analytics.

---

## 🏆 Project Highlights & Hackathon Criteria Compliance

| Criteria | Implementation Status | Tech Used |
| :--- | :--- | :--- |
| **Strict Restrictions** | Zero JavaScript, zero CSS frameworks, zero external charting libraries, zero artificial dependencies | Python 3, Django, NumPy, HTML5, Custom CSS |
| **Security & Auth** | Role-based authentication, CSRF protection, session management, and **3-consecutive-attempt lockout** with auto-reset | Django Auth + Custom Profile + Signals |
| **Leave Engine** | Inclusive day calculation, **Sunday exclusion**, Saturday counting, zero-day rejection, overlap prevention | Python `datetime` business logic service |
| **Atomic Integrity** | `transaction.atomic()` + `select_for_update()` concurrency lock; pending requests **never** deduct balance; deduction occurs **only** upon manager approval | Django ORM + SQLite Transactions |
| **NumPy Analytics** | Mean approved leave duration, median, standard deviation, quantiles (25th/75th), frequency distribution bins (1-2d, 3-5d, 6-10d, 11+d), team utilization % | NumPy 2.0 array vectorization |
| **Testing Suite** | **20 Automated Tests** covering all functional, edge-case, and role restrictions | Django `TestCase` (100% Passing) |
| **Demo Seeder** | Idempotent one-command demo seeder with pre-configured Manager and 3 Employees | `python manage.py seed_demo` |

---

## 🚀 Quick Start Guide

### 1. Environment Setup
```bash
# Navigate to the project folder
cd "/Users/tanishqsharma/Desktop/Python_See"

# Activate the virtual environment
source .venv/bin/activate

# Install dependencies (strictly restricted to Django, NumPy, asgiref, sqlparse)
pip install -r requirements.txt
```

### 2. Database Migrations
```bash
python manage.py migrate
```

### 3. Seed Demo Accounts & Sample Requests
```bash
python manage.py seed_demo
```

### 4. Run Automated Test Suite
```bash
python manage.py test
# Result: 20 passed tests in ~15s
```

### 5. Launch Local Development Server
```bash
python manage.py runserver 8000
```
Open **[http://127.0.0.1:8000/](http://127.0.0.1:8000/)** in your browser.

---

## 🔑 Hackathon Demo Credentials

| Role | Username | Password | Full Name | Department | Initial Quota |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Manager** | `manager` | `manager123` | Sarah Jenkins | Human Resources | 15 Days |
| **Employee 1** | `alice` | `alice123` | Alice Morgan | Engineering | 12 Days |
| **Employee 2** | `bob` | `bob123` | Bob Smith | Product Design | 12 Days |
| **Employee 3** | `carol` | `carol123` | Carol Davis | Marketing | 12 Days |

---

## 🏛️ System Architecture & Database Design

### 1. `EmployeeProfile` Model
Extends Django's built-in `User` model using a `OneToOneField`:
- `user`: `OneToOneField(User, on_delete=CASCADE)`
- `role`: `'EMPLOYEE'` or `'MANAGER'`
- `employee_id`: Unique identifier (e.g., `EMP001`)
- `department`: Departmental grouping (e.g., `Engineering`, `Marketing`)
- `total_leave_entitlement`: Default 12 days
- `used_leave`: Approved leave days consumed
- `failed_attempts`: Tracks failed logins for brute-force prevention
- `is_locked`: Locks account after 3 consecutive failures
- Computed Properties:
  - `remaining_leave`: `max(0, total_leave_entitlement - used_leave)`
  - `is_manager`: Returns `True` if manager
  - `is_employee`: Returns `True` if employee

### 2. `LeaveRequest` Model
Tracks employee leave requests with complete lifecycle status:
- `user`: Foreign key to `User`
- `from_date` / `to_date`: Inclusive date boundaries
- `days`: Working leave duration excluding Sundays
- `reason` & `description`: Stated purpose and handover notes
- `status`: `'Pending'`, `'Approved'`, `'Rejected'`, `'Cancelled'`
- `manager_remarks`: Reviewer comments
- `reviewed_by`: Foreign key to reviewing manager
- `created_at` / `reviewed_at`: Timestamps

### 3. `ActivityLog` Model
Immutable audit log recording:
- `actor`: User who triggered the action
- `action`: Event code (e.g., `LEAVE_APPLIED`, `LEAVE_APPROVED`, `LEAVE_REJECTED`, `ENTITLEMENT_ADJUSTED`)
- `description`: Human-readable audit trail
- `timestamp`: Automatic timestamp

---

## 🧮 Leave Calculation Engine (`leaves/services.py`)

1. **Sunday Exclusion**:
   - `count_leave_days(from_date, to_date)` iterates from `from_date` to `to_date` inclusive.
   - Evaluates `current.weekday() != 6` (Python `weekday()`: 0=Monday ... 6=Sunday).
   - Sundays are omitted from chargeable count. Saturdays count as working days.
2. **Zero-Day Rejection**: Applications spanning only non-working Sundays (0 chargeable days) are rejected.
3. **Overlap Prevention**: Checks if the user already has a `Pending` or `Approved` request in the date range.
4. **Balance Protection**: Checks that requested days do not exceed available remaining balance (`profile.remaining_leave`).
5. **No Deduction on Submit**: Submitting an application creates a `Pending` record and leaves the balance unchanged.
6. **Atomic Approval & Balance Deduction**:
   ```python
   with transaction.atomic():
       leave_request = LeaveRequest.objects.select_for_update().get(pk=request_id)
       profile = EmployeeProfile.objects.select_for_update().get(user=leave_request.user)
       profile.used_leave += leave_request.days
       profile.save()
       leave_request.status = LeaveRequest.STATUS_APPROVED
       leave_request.save()
   ```

---

## 📊 NumPy Numerical Analytics Engine (`leaves/analytics.py`)

NumPy is used meaningfully to derive quantitative workforce insights from SQLite:
- **Duration Statistics**:
  - `mean`: Average duration of approved leaves via `np.mean(dur_arr)`.
  - `median`: Median duration via `np.median(dur_arr)`.
  - `std_dev`: Dispersion measure via `np.std(dur_arr)`.
  - `min` / `max`: Duration extremes via `np.min()` / `np.max()`.
  - `p25` / `p75`: 25th and 75th percentiles via `np.percentile()`.
- **Workforce Utilization Rate**: Vectorized sum of used days divided by total entitlement across all employees (`sum(used) / sum(entitlement) * 100`).
- **Duration Distribution Bins**: Vectorized boolean masks evaluate frequencies in `[1-2]`, `[3-5]`, `[6-10]`, and `[11+]` day buckets, rendered with custom CSS meter bars.
- **Safe Empty Handling**: Fallback structures protect against zero division when no requests are recorded.

---

## 🎬 12-Step Hackathon Live Demonstration Scenario

Follow this live scenario during presentation to demonstrate all rubric criteria:

| Step | Action | Expected Demonstration Outcome |
| :---: | :--- | :--- |
| **1** | Open `http://127.0.0.1:8000/` | Split-layout login page renders with LeaveFlow branding and demo credentials pillbox. |
| **2** | Login as `alice` / `alice123` | Lands on Employee Self-Service Dashboard; shows 12 entitlement, 3 used, **9 days remaining**. |
| **3** | Click **"Apply for Leave"** | Fill start date (e.g., `2026-12-07`), end date (`2026-12-09`), reason `"Sprint Refactoring Workshop"`. Submit. |
| **4** | Open **"My Requests"** | New request is listed with status **Pending (Amber)**. Verify employee balance is **still 9 days** (not deducted). |
| **5** | Logout as Alice | Session invalidated, redirected to login with logout flash message. |
| **6** | Login as `manager` / `manager123` | Lands on Manager Control Panel. Top stat reflects pending requests. |
| **7** | Click **"Pending Requests"** | Table displays Alice's application with duration (3 days) and current available balance (9 days). |
| **8** | Click **"Approve"** on Alice's request | Opens dedicated confirmation page showing balance impact preview (9 - 3 = 6 days). Enter remark: `"Approved. Handover is solid."` Click Confirm. |
| **9** | Logout as Manager | Success flash confirms request approved and days deducted. |
| **10** | Login as `alice` | Alice's dashboard immediately shows used leave = 6 and **remaining balance = 6 days**. |
| **11** | Open **"My Requests"** | Alice's request is now **Approved (Green)** with manager's remark displayed. |
| **12** | Test Rejection & Negative Balance Protection | Login as Manager, reject a pending request with mandatory reason. Balance remains untouched. Demonstrate balance adjustment protection preventing negative balance. |

---

## 🧪 Automated Test Suite (20 Tests)

Run with:
```bash
python manage.py test leaves.tests
```

1. `test_01_employee_login`: Employee authentication & dashboard redirection.
2. `test_02_manager_login`: Manager authentication & dashboard redirection.
3. `test_03_invalid_credentials`: Validation and error message on incorrect password.
4. `test_04_three_consecutive_failed_logins_lockout`: Account lockout after 3 failed attempts & unlock handling.
5. `test_05_role_based_access_restrictions`: Employee blocked from manager pages (403) and manager blocked from employee application.
6. `test_06_valid_leave_application`: Submission persists with Pending status and zero premature balance reduction.
7. `test_07_invalid_date_range`: Validation error when end date is earlier than start date.
8. `test_08_sunday_exclusion`: Confirms Sunday is excluded from chargeable days.
9. `test_09_zero_day_leave_rejection`: Rejection of single-day Sunday requests.
10. `test_10_overlapping_leave_prevention`: Blocks concurrent or overlapping leave dates.
11. `test_11_insufficient_leave_balance`: Rejects requests exceeding remaining available quota.
12. `test_12_successful_approval_workflow`: Complete manager approval state machine with remarks.
13. `test_13_successful_rejection_workflow`: Rejection with mandatory reason.
14. `test_14_balance_deduction_after_approval`: Atomic deduction from employee's balance upon approval.
15. `test_15_no_balance_deduction_after_rejection`: Balance remains untouched after rejection.
16. `test_16_cancellation_of_pending_requests`: Employee can cancel pending requests without penalty.
17. `test_17_prevention_of_duplicate_approval`: Concurrency check blocks approving an already-approved request.
18. `test_18_unauthorized_employee_access`: Blocks employee from viewing or cancelling another employee's request.
19. `test_19_manager_balance_adjustment`: Controlled quota adjustments and prevention of negative balances.
20. `test_20_logout_and_session_invalidation`: Full session termination on logout.

---

## 📁 Repository Directory Structure

```text
/Users/tanishqsharma/Desktop/Python_See/
├── manage.py
├── requirements.txt
├── README.md
├── db.sqlite3
├── leave_manager/
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
└── leaves/
    ├── admin.py
    ├── analytics.py             # Meaningful NumPy numerical analysis
    ├── apps.py
    ├── context_processors.py    # Global navigation badge context
    ├── decorators.py            # Role-based @employee_required & @manager_required
    ├── forms.py                 # Clean Django forms & validations
    ├── models.py                # EmployeeProfile, LeaveRequest, ActivityLog
    ├── services.py              # Business calculation engine & atomic transactions
    ├── tests.py                 # 20 Automated Django test cases
    ├── urls.py                  # Clean RESTful URL routing
    ├── views.py                 # Complete Employee & Manager workflows
    ├── management/
    │   └── commands/
    │       ├── seed_demo.py     # Idempotent demo seeder
    │       └── seed_data.py     # Backwards-compatible alias
    ├── migrations/
    │   ├── 0001_initial.py
    │   └── 0002_alter_employeeprofile_options_and_more.py
    ├── static/
    │   └── leaves/
    │       └── style.css        # Pure Custom CSS (Zero JS / Zero frameworks)
    └── templates/
        └── leaves/
            ├── base.html
            ├── login.html
            ├── _messages.html
            ├── _status_pill.html
            ├── employee_dashboard.html
            ├── apply_leave.html
            ├── employee_requests.html
            ├── request_detail.html
            ├── employee_balance.html
            ├── employee_profile.html
            ├── manager_dashboard.html
            ├── manager_pending.html
            ├── manager_approve.html
            ├── manager_reject.html
            ├── manager_all_requests.html
            ├── manager_employees.html
            ├── manager_employee_add.html
            ├── manager_employee_detail.html
            ├── manager_employee_edit.html
            ├── manager_balances.html
            ├── manager_adjust_balance.html
            └── manager_reports.html
```
