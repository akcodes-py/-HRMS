from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from employees.models import Employee

from .models import Attendance, LeaveRequest

User = get_user_model()


def make_user(email, role=User.Role.EMPLOYEE, **extra):
    return User.objects.create_user(
        username=email.split("@")[0],
        email=email,
        password="Pass@12345",
        role=role,
        **extra,
    )


class CheckInOutTests(APITestCase):
    def setUp(self):
        self.worker = make_user("worker@example.com")
        self.employee = self.worker.employee
        self.client.force_authenticate(self.worker)

    def test_check_in_creates_record_for_today(self):
        response = self.client.post(reverse("attendance-check-in"))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        record = Attendance.objects.get(employee=self.employee)
        self.assertEqual(record.date, timezone.localdate())
        self.assertIsNotNone(record.check_in)
        self.assertIn(record.status, {Attendance.Status.PRESENT, Attendance.Status.LATE})

    def test_second_check_in_is_rejected(self):
        self.client.post(reverse("attendance-check-in"))
        response = self.client.post(reverse("attendance-check-in"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Attendance.objects.filter(employee=self.employee).count(), 1)

    def test_check_out_requires_check_in(self):
        response = self.client.post(reverse("attendance-check-out"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_check_out_records_time(self):
        self.client.post(reverse("attendance-check-in"))
        response = self.client.post(reverse("attendance-check-out"))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        record = Attendance.objects.get(employee=self.employee)
        self.assertIsNotNone(record.check_out)
        self.assertIsNotNone(response.data["check_out_time"])

        response = self.client.post(reverse("attendance-check-out"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_today_reports_state(self):
        response = self.client.get(reverse("attendance-today"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["checked_in"])

        self.client.post(reverse("attendance-check-in"))
        response = self.client.get(reverse("attendance-today"))
        self.assertTrue(response.data["checked_in"])
        self.assertFalse(response.data["checked_out"])


class AttendanceScopeTests(APITestCase):
    def setUp(self):
        self.worker = make_user("worker@example.com")
        self.other = make_user("other@example.com")
        self.hr = make_user("hr@example.com", User.Role.HR)
        self.today = timezone.localdate()
        Attendance.objects.create(
            employee=self.worker.employee, date=self.today, status=Attendance.Status.PRESENT
        )
        Attendance.objects.create(
            employee=self.other.employee, date=self.today, status=Attendance.Status.ABSENT
        )

    def test_employee_only_sees_own_attendance(self):
        self.client.force_authenticate(self.worker)
        response = self.client.get(reverse("attendance-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["employee_code"], self.worker.employee.employee_id)

    def test_hr_sees_everyone(self):
        self.client.force_authenticate(self.hr)
        response = self.client.get(reverse("attendance-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)

    def test_manager_sees_direct_reports(self):
        manager = make_user("manager@example.com", User.Role.MANAGER)
        self.worker.employee.manager = manager.employee
        self.worker.employee.save(update_fields=["manager"])
        self.client.force_authenticate(manager)
        response = self.client.get(reverse("attendance-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        codes = {row["employee_code"] for row in response.data["results"]}
        self.assertIn(self.worker.employee.employee_id, codes)
        self.assertNotIn(self.other.employee.employee_id, codes)

    def test_summary_aggregates_hours(self):
        self.client.force_authenticate(self.hr)
        response = self.client.get(reverse("attendance-summary"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_records"], 2)
        self.assertIn("by_status", response.data)
        self.assertIn("daily", response.data)

    def test_bulk_mark_is_hr_only(self):
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            reverse("attendance-bulk-mark"),
            {"date": str(self.today - timedelta(days=3)), "status": "ABSENT"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_bulk_mark_creates_missing_records(self):
        self.client.force_authenticate(self.hr)
        target = self.today - timedelta(days=3)
        response = self.client.post(
            reverse("attendance-bulk-mark"),
            {"date": str(target), "status": "ABSENT"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertGreaterEqual(response.data["created"], 2)
        self.assertTrue(
            Attendance.objects.filter(date=target, status="ABSENT").count() >= 2
        )
        # Running it again should not duplicate rows.
        response = self.client.post(
            reverse("attendance-bulk-mark"),
            {"date": str(target), "status": "ABSENT"},
            format="json",
        )
        self.assertEqual(response.data["created"], 0)

    def test_employee_cannot_create_attendance_for_someone_else(self):
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            reverse("attendance-list"),
            {
                "employee": self.other.employee.id,
                "date": str(self.today - timedelta(days=1)),
                "status": "PRESENT",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class LeaveTests(APITestCase):
    def setUp(self):
        self.worker = make_user("worker@example.com")
        self.other = make_user("other@example.com")
        self.hr = make_user("hr@example.com", User.Role.HR)
        self.start = timezone.localdate() + timedelta(days=10)
        self.end = self.start + timedelta(days=2)

    def _payload(self, **overrides):
        payload = {
            "leave_type": "CASUAL",
            "start_date": str(self.start),
            "end_date": str(self.end),
            "reason": "Family function",
        }
        payload.update(overrides)
        return payload

    def test_employee_creates_own_leave(self):
        self.client.force_authenticate(self.worker)
        response = self.client.post(reverse("leave-list"), self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        leave = LeaveRequest.objects.get()
        self.assertEqual(leave.employee, self.worker.employee)
        self.assertEqual(leave.status, LeaveRequest.Status.PENDING)

    def test_overlapping_leave_is_rejected(self):
        self.client.force_authenticate(self.worker)
        self.client.post(reverse("leave-list"), self._payload(), format="json")
        response = self.client.post(
            reverse("leave-list"),
            self._payload(start_date=str(self.start + timedelta(days=1)), end_date=str(self.end)),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_end_before_start_is_rejected(self):
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            reverse("leave-list"),
            self._payload(end_date=str(self.start - timedelta(days=2))),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_approval_marks_attendance_as_leave(self):
        leave = LeaveRequest.objects.create(
            employee=self.worker.employee,
            leave_type="CASUAL",
            start_date=self.start,
            end_date=self.end,
            reason="Trip",
        )
        self.client.force_authenticate(self.hr)
        response = self.client.post(
            reverse("leave-decide", args=[leave.pk]),
            {"status": "APPROVED", "review_comment": "Approved"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        leave.refresh_from_db()
        self.assertEqual(leave.status, LeaveRequest.Status.APPROVED)
        self.assertEqual(leave.reviewed_by, self.hr)
        self.assertEqual(
            Attendance.objects.filter(
                employee=self.worker.employee, status=Attendance.Status.LEAVE
            ).count(),
            3,
        )

    def test_rejection_does_not_touch_attendance(self):
        leave = LeaveRequest.objects.create(
            employee=self.worker.employee,
            leave_type="SICK",
            start_date=self.start,
            end_date=self.start,
            reason="Flu",
        )
        self.client.force_authenticate(self.hr)
        response = self.client.post(
            reverse("leave-decide", args=[leave.pk]), {"status": "REJECTED"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Attendance.objects.filter(employee=self.worker.employee).count(), 0)

    def test_employee_cannot_decide(self):
        leave = LeaveRequest.objects.create(
            employee=self.worker.employee,
            leave_type="SICK",
            start_date=self.start,
            end_date=self.start,
            reason="Flu",
        )
        self.client.force_authenticate(self.worker)
        response = self.client.post(
            reverse("leave-decide", args=[leave.pk]), {"status": "APPROVED"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_already_reviewed_leave_cannot_be_decided_again(self):
        leave = LeaveRequest.objects.create(
            employee=self.worker.employee,
            leave_type="SICK",
            start_date=self.start,
            end_date=self.start,
            reason="Flu",
            status=LeaveRequest.Status.APPROVED,
        )
        self.client.force_authenticate(self.hr)
        response = self.client.post(
            reverse("leave-decide", args=[leave.pk]), {"status": "REJECTED"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_balance_lists_every_leave_type(self):
        self.client.force_authenticate(self.worker)
        LeaveRequest.objects.create(
            employee=self.worker.employee,
            leave_type="CASUAL",
            start_date=self.start,
            end_date=self.start,
            reason="Trip",
            status=LeaveRequest.Status.APPROVED,
        )
        response = self.client.get(reverse("leave-balance"), {"year": self.start.year})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        balances = {row["leave_type"]: row for row in response.data["balances"]}
        self.assertEqual(len(balances), len(LeaveRequest.LeaveType.values))
        self.assertEqual(balances["CASUAL"]["used"], 1)
        self.assertEqual(balances["CASUAL"]["remaining"], 11)

    def test_employee_only_sees_own_leaves(self):
        LeaveRequest.objects.create(
            employee=self.worker.employee,
            leave_type="CASUAL",
            start_date=self.start,
            end_date=self.start,
            reason="Mine",
        )
        LeaveRequest.objects.create(
            employee=self.other.employee,
            leave_type="SICK",
            start_date=self.start,
            end_date=self.start,
            reason="Theirs",
        )
        self.client.force_authenticate(self.worker)
        response = self.client.get(reverse("leave-list"))
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["employee_code"], self.worker.employee.employee_id)


class LeaveCancelRevertTests(APITestCase):
    def setUp(self):
        self.worker = make_user("worker@example.com")
        self.hr = make_user("hr@example.com", User.Role.HR)
        self.start = timezone.localdate() + timedelta(days=1)
        self.leave = LeaveRequest.objects.create(
            employee=self.worker.employee,
            leave_type="CASUAL",
            start_date=self.start,
            end_date=self.start + timedelta(days=1),
            reason="Trip",
        )

    def test_cancelling_approved_leave_reverts_attendance(self):
        self.client.force_authenticate(self.hr)
        response = self.client.post(
            reverse("leave-decide", args=[self.leave.pk]),
            {"status": "APPROVED"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            Attendance.objects.filter(employee=self.worker.employee, status=Attendance.Status.LEAVE).count(),
            2,
        )

        self.client.force_authenticate(self.worker)
        response = self.client.post(reverse("leave-cancel", args=[self.leave.pk]))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], "CANCELLED")
        self.assertEqual(
            Attendance.objects.filter(employee=self.worker.employee, status=Attendance.Status.LEAVE).count(),
            0,
        )

    def test_cancelling_rejected_leave_is_rejected(self):
        self.leave.status = LeaveRequest.Status.REJECTED
        self.leave.save()
        self.client.force_authenticate(self.worker)
        response = self.client.post(reverse("leave-cancel", args=[self.leave.pk]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
