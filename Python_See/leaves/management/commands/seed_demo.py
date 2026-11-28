from datetime import date
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from leaves.models import ActivityLog, EmployeeProfile, LeaveRequest


class Command(BaseCommand):
    """Seed comprehensive, idempotent demo accounts and requests for LeaveFlow HR SaaS."""

    help = 'Seed demo accounts (manager, alice, bob, carol) and sample requests for LeaveFlow.'

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("== Seeding LeaveFlow Demo Accounts & Sample Data =="))

        # 1. Manager Account
        mgr_user, _ = User.objects.get_or_create(
            username='manager',
            defaults={
                'first_name': 'Sarah',
                'last_name': 'Jenkins',
                'email': 'sarah.jenkins@leaveflow.com',
                'is_staff': True,
            },
        )
        mgr_user.set_password('manager123')
        mgr_user.save()

        mgr_profile, _ = EmployeeProfile.objects.get_or_create(
            user=mgr_user,
            defaults={
                'role': EmployeeProfile.ROLE_MANAGER,
                'employee_id': 'MGR001',
                'department': 'Human Resources',
                'total_leave_entitlement': 15,
                'used_leave': 0,
            },
        )
        mgr_profile.is_locked = False
        mgr_profile.failed_attempts = 0
        mgr_profile.save()
        self.stdout.write(self.style.SUCCESS("✓ Manager: manager / manager123 (Sarah Jenkins - HR)"))

        # 2. Employee Accounts
        demo_employees = [
            ('alice', 'alice123', 'Alice', 'Morgan', 'alice.morgan@leaveflow.com', 'EMP001', 'Engineering', 12),
            ('bob', 'bob123', 'Bob', 'Smith', 'bob.smith@leaveflow.com', 'EMP002', 'Product Design', 12),
            ('carol', 'carol123', 'Carol', 'Davis', 'carol.davis@leaveflow.com', 'EMP003', 'Marketing', 12),
        ]

        employee_profiles = {}
        for username, pwd, fname, lname, email, emp_id, dept, entitlement in demo_employees:
            emp_user, _ = User.objects.get_or_create(
                username=username,
                defaults={
                    'first_name': fname,
                    'last_name': lname,
                    'email': email,
                },
            )
            emp_user.set_password(pwd)
            emp_user.save()

            profile, _ = EmployeeProfile.objects.get_or_create(
                user=emp_user,
                defaults={
                    'role': EmployeeProfile.ROLE_EMPLOYEE,
                    'employee_id': emp_id,
                    'department': dept,
                    'total_leave_entitlement': entitlement,
                    'used_leave': 0,
                },
            )
            profile.is_locked = False
            profile.failed_attempts = 0
            profile.department = dept
            profile.employee_id = emp_id
            profile.total_leave_entitlement = entitlement
            profile.save()
            employee_profiles[username] = (emp_user, profile)
            self.stdout.write(self.style.SUCCESS(f"✓ Employee: {username} / {pwd} ({fname} {lname} - {dept})"))

        # 3. Seed Realistic Historical Approved Requests
        # Clean existing sample requests to ensure idempotent re-runs
        LeaveRequest.objects.all().delete()
        ActivityLog.objects.all().delete()

        # Alice: 3 days approved in Oct 2026
        req1 = LeaveRequest.objects.create(
            user=employee_profiles['alice'][0],
            from_date=date(2026, 10, 5),
            to_date=date(2026, 10, 7),
            days=3,
            reason='Attended Developer Summit & Architecture Workshop',
            description='Represented company at annual tech summit and completed certification.',
            status=LeaveRequest.STATUS_APPROVED,
            manager_remarks='Approved. Excellent learning opportunity for the team.',
            reviewed_by=mgr_user,
            reviewed_at=timezone.now(),
        )

        # Bob: 4 days approved in Sep 2026
        req2 = LeaveRequest.objects.create(
            user=employee_profiles['bob'][0],
            from_date=date(2026, 9, 14),
            to_date=date(2026, 9, 17),
            days=4,
            reason='Annual Family Vacation',
            description='Travel out of state with family.',
            status=LeaveRequest.STATUS_APPROVED,
            manager_remarks='Approved. Enjoy your time off!',
            reviewed_by=mgr_user,
            reviewed_at=timezone.now(),
        )

        # Carol: 2 days approved in Oct 2026
        req3 = LeaveRequest.objects.create(
            user=employee_profiles['carol'][0],
            from_date=date(2026, 10, 19),
            to_date=date(2026, 10, 20),
            days=2,
            reason='Personal Medical Checkup & Recovery',
            description='Routine preventive health checkup.',
            status=LeaveRequest.STATUS_APPROVED,
            manager_remarks='Approved. Take good care.',
            reviewed_by=mgr_user,
            reviewed_at=timezone.now(),
        )

        # Synchronize used leave balances
        employee_profiles['alice'][1].used_leave = 3
        employee_profiles['alice'][1].save()

        employee_profiles['bob'][1].used_leave = 4
        employee_profiles['bob'][1].save()

        employee_profiles['carol'][1].used_leave = 2
        employee_profiles['carol'][1].save()

        # 4. Seed Upcoming Pending Requests (Ready for Demo Evaluation)
        # Alice Pending Request: 2 days (4 Dec 2026 to 5 Dec 2026 - Friday & Saturday)
        req_p1 = LeaveRequest.objects.create(
            user=employee_profiles['alice'][0],
            from_date=date(2026, 12, 4),
            to_date=date(2026, 12, 5),
            days=2,
            reason='Cloud Architecture Conference',
            description='Attending 2-day hands-on cloud scaling workshop. Deliverables covered by peer review.',
            status=LeaveRequest.STATUS_PENDING,
        )

        # Bob Pending Request: 3 days (14 Dec 2026 to 16 Dec 2026 - Monday to Wednesday)
        req_p2 = LeaveRequest.objects.create(
            user=employee_profiles['bob'][0],
            from_date=date(2026, 12, 14),
            to_date=date(2026, 12, 16),
            days=3,
            reason='Family Milestone Celebration & Travel',
            description='Family gathering out of town.',
            status=LeaveRequest.STATUS_PENDING,
        )

        # 5. Seed Activity Logs
        ActivityLog.objects.create(
            actor=mgr_user,
            action='LEAVE_APPROVED',
            description="Approved request #REQ-0001 for alice (3 days). Remarks: 'Approved. Excellent learning opportunity.'",
        )
        ActivityLog.objects.create(
            actor=mgr_user,
            action='LEAVE_APPROVED',
            description="Approved request #REQ-0002 for bob (4 days). Remarks: 'Approved. Enjoy your time off!'",
        )
        ActivityLog.objects.create(
            actor=employee_profiles['alice'][0],
            action='LEAVE_APPLIED',
            description="Submitted leave request #REQ-0004 for 2 day(s) (2026-12-04 to 2026-12-05).",
        )
        ActivityLog.objects.create(
            actor=employee_profiles['bob'][0],
            action='LEAVE_APPLIED',
            description="Submitted leave request #REQ-0005 for 3 day(s) (2026-12-14 to 2026-12-16).",
        )

        self.stdout.write(self.style.SUCCESS("✓ Seeded sample historical approved requests (NumPy ready)"))
        self.stdout.write(self.style.SUCCESS("✓ Seeded pending requests for Alice and Bob (Demo ready)"))
        self.stdout.write(self.style.SUCCESS("✓ All balances synchronized accurately."))
        self.stdout.write(self.style.NOTICE("== Seeding Completed Successfully! =="))
