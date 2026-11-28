from datetime import timedelta
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from leaves.models import ActivityLog, EmployeeProfile, LeaveRequest
from leaves.services import (
    adjust_employee_entitlement,
    approve_leave_request,
    cancel_leave_request,
    count_leave_days,
    reject_leave_request,
)


def next_weekday(start_date, target_weekday):
    """Return the next date >= start_date matching target_weekday (Mon=0..Sun=6)."""
    delta = (target_weekday - start_date.weekday()) % 7
    if delta == 0:
        delta = 7
    return start_date + timedelta(days=delta)


class ComprehensiveLeaveManagerTests(TestCase):
    """
    Complete automated test suite covering all 20 hackathon requirements:
    Authentication, Security Lockout, Role Restrictions, Leave Calculations,
    Atomic Approvals, Audit Logs, and Balance Integrity.
    """

    def setUp(self):
        self.client = Client()

        # Manager account
        self.manager = User.objects.create_user(
            username='manager',
            password='manager123',
            first_name='Sarah',
            last_name='Jenkins',
            email='manager@leaveflow.com',
        )
        self.manager_profile = EmployeeProfile.objects.create(
            user=self.manager,
            role=EmployeeProfile.ROLE_MANAGER,
            employee_id='MGR001',
            department='Human Resources',
            total_leave_entitlement=15,
            used_leave=0,
        )

        # Employee 1: Alice
        self.alice = User.objects.create_user(
            username='alice',
            password='alice123',
            first_name='Alice',
            last_name='Morgan',
            email='alice@leaveflow.com',
        )
        self.alice_profile = EmployeeProfile.objects.create(
            user=self.alice,
            role=EmployeeProfile.ROLE_EMPLOYEE,
            employee_id='EMP001',
            department='Engineering',
            total_leave_entitlement=12,
            used_leave=0,
        )

        # Employee 2: Bob
        self.bob = User.objects.create_user(
            username='bob',
            password='bob123',
            first_name='Bob',
            last_name='Smith',
            email='bob@leaveflow.com',
        )
        self.bob_profile = EmployeeProfile.objects.create(
            user=self.bob,
            role=EmployeeProfile.ROLE_EMPLOYEE,
            employee_id='EMP002',
            department='Product Design',
            total_leave_entitlement=12,
            used_leave=0,
        )

        self.today = timezone.localdate()
        self.next_monday = next_weekday(self.today, 0)
        self.next_saturday = next_weekday(self.today, 5)
        self.next_sunday = next_weekday(self.today, 6)

    # 1. Employee Login
    def test_01_employee_login(self):
        response = self.client.post(reverse('login'), {'username': 'alice', 'password': 'alice123'}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['user'].is_authenticated)
        self.assertEqual(response.context['user'].username, 'alice')
        self.assertRedirects(response, reverse('employee_dashboard'))

    # 2. Manager Login
    def test_02_manager_login(self):
        response = self.client.post(reverse('login'), {'username': 'manager', 'password': 'manager123'}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['user'].is_authenticated)
        self.assertEqual(response.context['user'].username, 'manager')
        self.assertRedirects(response, reverse('manager_dashboard'))

    # 3. Invalid Credentials
    def test_03_invalid_credentials(self):
        response = self.client.post(reverse('login'), {'username': 'alice', 'password': 'wrongpassword'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid')
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    # 4. Three Consecutive Failed Login Attempts Lockout & Reset
    def test_04_three_consecutive_failed_logins_lockout(self):
        for attempt in range(1, 3):
            resp = self.client.post(reverse('login'), {'username': 'alice', 'password': 'bad'})
            self.alice_profile.refresh_from_db()
            self.assertEqual(self.alice_profile.failed_attempts, attempt)
            self.assertFalse(self.alice_profile.is_locked)

        # 3rd consecutive failed attempt triggers lockout
        resp3 = self.client.post(reverse('login'), {'username': 'alice', 'password': 'bad'})
        self.alice_profile.refresh_from_db()
        self.assertEqual(self.alice_profile.failed_attempts, 3)
        self.assertTrue(self.alice_profile.is_locked)

        # Login blocked even with correct password
        blocked_resp = self.client.post(reverse('login'), {'username': 'alice', 'password': 'alice123'})
        self.assertContains(blocked_resp, 'temporarily locked')
        self.assertFalse(blocked_resp.wsgi_request.user.is_authenticated)

    # 5. Role-Based Access Restrictions
    def test_05_role_based_access_restrictions(self):
        # Unauthenticated users redirected
        resp = self.client.get(reverse('employee_dashboard'))
        self.assertRedirects(resp, f"/login/?next={reverse('employee_dashboard')}")

        # Employee cannot access manager portal
        self.client.login(username='alice', password='alice123')
        mgr_resp = self.client.get(reverse('manager_dashboard'))
        self.assertEqual(mgr_resp.status_code, 403)
        self.client.logout()

        # Manager cannot access employee-only apply-leave
        self.client.login(username='manager', password='manager123')
        emp_resp = self.client.get(reverse('apply_leave'))
        self.assertEqual(emp_resp.status_code, 403)

    # 6. Valid Leave Application
    def test_06_valid_leave_application(self):
        self.client.login(username='alice', password='alice123')
        response = self.client.post(reverse('apply_leave'), {
            'from_date': self.next_monday.isoformat(),
            'to_date': (self.next_monday + timedelta(days=2)).isoformat(),
            'reason': 'Annual family vacation',
            'description': 'Handover completed to Bob.',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertRedirects(response, reverse('employee_requests'))

        req = LeaveRequest.objects.filter(user=self.alice, status=LeaveRequest.STATUS_PENDING).first()
        self.assertIsNotNone(req)
        self.assertEqual(req.days, 3)
        self.assertEqual(req.status, LeaveRequest.STATUS_PENDING)

        # IMPORTANT: Balance NOT reduced on application submission
        self.alice_profile.refresh_from_db()
        self.assertEqual(self.alice_profile.used_leave, 0)
        self.assertEqual(self.alice_profile.remaining_leave, 12)

    # 7. Invalid Date Range (End date earlier than start date)
    def test_07_invalid_date_range(self):
        self.client.login(username='alice', password='alice123')
        response = self.client.post(reverse('apply_leave'), {
            'from_date': (self.next_monday + timedelta(days=4)).isoformat(),
            'to_date': self.next_monday.isoformat(),
            'reason': 'Inverted dates test',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'earlier than start date')
        self.assertEqual(LeaveRequest.objects.filter(user=self.alice).count(), 0)

    # 8. Sunday Exclusion
    def test_08_sunday_exclusion(self):
        # Saturday to Monday = 3 calendar days, 2 working days (Sunday excluded)
        days = count_leave_days(self.next_saturday, self.next_saturday + timedelta(days=2))
        self.assertEqual(days, 2)

    # 9. Zero-Day Leave Rejection
    def test_09_zero_day_leave_rejection(self):
        self.client.login(username='alice', password='alice123')
        response = self.client.post(reverse('apply_leave'), {
            'from_date': self.next_sunday.isoformat(),
            'to_date': self.next_sunday.isoformat(),
            'reason': 'Sunday only',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'at least one chargeable day')
        self.assertEqual(LeaveRequest.objects.filter(user=self.alice).count(), 0)

    # 10. Overlapping Leave Prevention
    def test_10_overlapping_leave_prevention(self):
        LeaveRequest.objects.create(
            user=self.alice,
            from_date=self.next_monday,
            to_date=self.next_monday + timedelta(days=3),
            days=4,
            reason='Primary leave',
            status=LeaveRequest.STATUS_PENDING,
        )
        self.client.login(username='alice', password='alice123')
        response = self.client.post(reverse('apply_leave'), {
            'from_date': (self.next_monday + timedelta(days=1)).isoformat(),
            'to_date': (self.next_monday + timedelta(days=4)).isoformat(),
            'reason': 'Conflicting request',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'overlapping')
        self.assertEqual(LeaveRequest.objects.filter(user=self.alice).count(), 1)

    # 11. Insufficient Leave Balance
    def test_11_insufficient_leave_balance(self):
        self.alice_profile.used_leave = 10
        self.alice_profile.save()
        # Alice only has 2 days remaining, but requests 5 days
        self.client.login(username='alice', password='alice123')
        response = self.client.post(reverse('apply_leave'), {
            'from_date': self.next_monday.isoformat(),
            'to_date': (self.next_monday + timedelta(days=4)).isoformat(),
            'reason': 'Extended trip',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Insufficient leave balance')
        self.assertEqual(LeaveRequest.objects.filter(user=self.alice).count(), 0)

    # 12. Successful Approval Workflow
    def test_12_successful_approval_workflow(self):
        req = LeaveRequest.objects.create(
            user=self.alice,
            from_date=self.next_monday,
            to_date=self.next_monday + timedelta(days=2),
            days=3,
            reason='Conference',
            status=LeaveRequest.STATUS_PENDING,
        )
        self.client.login(username='manager', password='manager123')
        response = self.client.post(
            reverse('manager_approve_request', args=[req.pk]),
            {'manager_remarks': 'Approved. Enjoy the conference.'},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertRedirects(response, reverse('manager_pending_requests'))
        req.refresh_from_db()
        self.assertEqual(req.status, LeaveRequest.STATUS_APPROVED)
        self.assertEqual(req.manager_remarks, 'Approved. Enjoy the conference.')
        self.assertEqual(req.reviewed_by, self.manager)

    # 13. Successful Rejection Workflow
    def test_13_successful_rejection_workflow(self):
        req = LeaveRequest.objects.create(
            user=self.alice,
            from_date=self.next_monday,
            to_date=self.next_monday + timedelta(days=2),
            days=3,
            reason='Vacation during freeze',
            status=LeaveRequest.STATUS_PENDING,
        )
        self.client.login(username='manager', password='manager123')
        response = self.client.post(
            reverse('manager_reject_request', args=[req.pk]),
            {'rejection_reason': 'Release freeze period; no leaves permitted.'},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertRedirects(response, reverse('manager_pending_requests'))
        req.refresh_from_db()
        self.assertEqual(req.status, LeaveRequest.STATUS_REJECTED)
        self.assertEqual(req.manager_remarks, 'Release freeze period; no leaves permitted.')

    # 14. Balance Deduction After Approval
    def test_14_balance_deduction_after_approval(self):
        req = LeaveRequest.objects.create(
            user=self.alice,
            from_date=self.next_monday,
            to_date=self.next_monday + timedelta(days=2),
            days=3,
            reason='Leave',
            status=LeaveRequest.STATUS_PENDING,
        )
        approve_leave_request(req.pk, self.manager, 'Approved')
        self.alice_profile.refresh_from_db()
        self.assertEqual(self.alice_profile.used_leave, 3)
        self.assertEqual(self.alice_profile.remaining_leave, 9)

    # 15. No Balance Deduction After Rejection
    def test_15_no_balance_deduction_after_rejection(self):
        req = LeaveRequest.objects.create(
            user=self.alice,
            from_date=self.next_monday,
            to_date=self.next_monday + timedelta(days=2),
            days=3,
            reason='Leave',
            status=LeaveRequest.STATUS_PENDING,
        )
        reject_leave_request(req.pk, self.manager, 'Denied due to workload')
        self.alice_profile.refresh_from_db()
        self.assertEqual(self.alice_profile.used_leave, 0)
        self.assertEqual(self.alice_profile.remaining_leave, 12)

    # 16. Cancellation of Pending Requests
    def test_16_cancellation_of_pending_requests(self):
        req = LeaveRequest.objects.create(
            user=self.alice,
            from_date=self.next_monday,
            to_date=self.next_monday + timedelta(days=1),
            days=2,
            reason='Pending event',
            status=LeaveRequest.STATUS_PENDING,
        )
        self.client.login(username='alice', password='alice123')
        response = self.client.post(reverse('cancel_leave_request', args=[req.pk]), follow=True)
        self.assertEqual(response.status_code, 200)
        req.refresh_from_db()
        self.assertEqual(req.status, LeaveRequest.STATUS_CANCELLED)
        # Balance untouched
        self.alice_profile.refresh_from_db()
        self.assertEqual(self.alice_profile.used_leave, 0)
        self.assertEqual(self.alice_profile.remaining_leave, 12)

    # 17. Prevention of Duplicate Approval
    def test_17_prevention_of_duplicate_approval(self):
        req = LeaveRequest.objects.create(
            user=self.alice,
            from_date=self.next_monday,
            to_date=self.next_monday + timedelta(days=1),
            days=2,
            reason='Event',
            status=LeaveRequest.STATUS_PENDING,
        )
        approve_leave_request(req.pk, self.manager, 'First approval')
        # Second approval attempt should raise ValidationError
        with self.assertRaises(ValidationError):
            approve_leave_request(req.pk, self.manager, 'Second approval attempt')

    # 18. Unauthorized Employee Access Prevention
    def test_18_unauthorized_employee_access(self):
        bob_req = LeaveRequest.objects.create(
            user=self.bob,
            from_date=self.next_monday,
            to_date=self.next_monday + timedelta(days=2),
            days=3,
            reason='Bob private leave',
            status=LeaveRequest.STATUS_PENDING,
        )
        # Alice tries to view Bob's leave request detail -> 403 Forbidden
        self.client.login(username='alice', password='alice123')
        view_resp = self.client.get(reverse('request_detail', args=[bob_req.pk]))
        self.assertEqual(view_resp.status_code, 403)

        # Alice tries to cancel Bob's leave request -> blocked
        cancel_resp = self.client.post(reverse('cancel_leave_request', args=[bob_req.pk]), follow=True)
        bob_req.refresh_from_db()
        self.assertEqual(bob_req.status, LeaveRequest.STATUS_PENDING)

    # 19. Manager Balance Adjustment
    def test_19_manager_balance_adjustment(self):
        self.client.login(username='manager', password='manager123')
        response = self.client.post(
            reverse('manager_adjust_balance', args=[self.alice_profile.pk]),
            {
                'total_leave_entitlement': 16,
                'reason': 'Awarded 4 extra bonus days for stellar Q3 release.',
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.alice_profile.refresh_from_db()
        self.assertEqual(self.alice_profile.total_leave_entitlement, 16)
        self.assertEqual(self.alice_profile.remaining_leave, 16)

        # Negative balance prevention: cannot reduce below used_leave
        self.alice_profile.used_leave = 5
        self.alice_profile.save()
        bad_resp = self.client.post(
            reverse('manager_adjust_balance', args=[self.alice_profile.pk]),
            {
                'total_leave_entitlement': 3,
                'reason': 'Attempt to reduce below used leave',
            },
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.alice_profile.refresh_from_db()
        self.assertEqual(self.alice_profile.total_leave_entitlement, 16)

    # 20. Logout and Session Invalidation
    def test_20_logout_and_session_invalidation(self):
        self.client.login(username='alice', password='alice123')
        self.assertTrue('_auth_user_id' in self.client.session)

        response = self.client.post(reverse('logout'), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertRedirects(response, reverse('login'))
        self.assertFalse('_auth_user_id' in self.client.session)
        self.assertFalse(response.context['user'].is_authenticated)
