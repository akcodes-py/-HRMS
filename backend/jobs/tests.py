from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from rest_framework import status
from rest_framework.test import APITestCase
from django.test import TransactionTestCase

from employees.models import Department
from tenancy.models import Organization

from .models import CandidateInterviewInvite, CandidateScreening, JobApplication, JobPosting

User = get_user_model()


def make_user(email, role=User.Role.EMPLOYEE, **extra):
    return User.objects.create_user(
        username=email.split("@")[0],
        email=email,
        password="Pass@12345",
        role=role,
        **extra,
    )


class JobPostingTests(APITestCase):
    def setUp(self):
        self.hr = make_user("hr@example.com", User.Role.HR)
        self.worker = make_user("worker@example.com")
        self.department = Department.objects.create(name="Engineering", code="ENG")
        self.client.force_authenticate(self.hr)

    def _payload(self, **overrides):
        payload = {
            "title": "Backend Engineer",
            "department": self.department.id,
            "description": "Build APIs",
            "location": "Remote",
            "is_remote": True,
            "employment_type": "FULL_TIME",
            "experience_min": 2,
            "experience_max": 5,
            "salary_min": "80000",
            "salary_max": "120000",
            "openings": 2,
            "status": "OPEN",
        }
        payload.update(overrides)
        return payload

    def test_hr_creates_posting(self):
        response = self.client.post(reverse("job-list"), self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        job = JobPosting.objects.get()
        self.assertEqual(job.posted_by, self.hr)
        self.assertEqual(response.data["department_name"], "Engineering")

    def test_employee_cannot_create_posting(self):
        self.client.force_authenticate(self.worker)
        response = self.client.post(reverse("job-list"), self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_salary_range_validation(self):
        response = self.client.post(
            reverse("job-list"),
            self._payload(salary_min="150000", salary_max="90000"),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_experience_range_validation(self):
        response = self.client.post(
            reverse("job-list"),
            self._payload(experience_min=8, experience_max=2),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_public_endpoint_needs_no_auth_and_only_open_jobs(self):
        JobPosting.objects.create(title="Open Role", status=JobPosting.Status.OPEN)
        JobPosting.objects.create(title="Draft Role", status=JobPosting.Status.DRAFT)
        self.client.force_authenticate(None)
        response = self.client.get(reverse("job-public"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = {row["title"] for row in response.data}
        self.assertEqual(titles, {"Open Role"})

    def test_stats(self):
        job = JobPosting.objects.create(title="Open Role", status=JobPosting.Status.OPEN)
        JobApplication.objects.create(job=job, candidate_name="A", email="a@example.com")
        response = self.client.get(reverse("job-stats"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["open_jobs"], 1)
        self.assertEqual(response.data["total_applications"], 1)


class JobApplicationTests(APITestCase):
    def setUp(self):
        self.hr = make_user("hr@example.com", User.Role.HR)
        self.job = JobPosting.objects.create(title="Designer", status=JobPosting.Status.OPEN)
        self.client.force_authenticate(self.hr)

    def _payload(self, **overrides):
        payload = {
            "job": self.job.id,
            "candidate_name": "Asha Verma",
            "email": "asha@example.com",
            "phone": "9999999999",
            "source": "LinkedIn",
        }
        payload.update(overrides)
        return payload

    def test_create_application(self):
        response = self.client.post(
            reverse("application-list"), self._payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["stage"], JobApplication.Stage.APPLIED)

    def test_duplicate_application_for_same_job_and_email(self):
        self.client.post(reverse("application-list"), self._payload(), format="json")
        response = self.client.post(
            reverse("application-list"), self._payload(), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_rating_must_be_between_zero_and_five(self):
        response = self.client.post(
            reverse("application-list"), self._payload(rating=9), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_move_stage_and_appends_notes(self):
        application = JobApplication.objects.create(
            job=self.job, candidate_name="Asha", email="asha@example.com", notes="Initial"
        )
        response = self.client.post(
            reverse("application-move-stage", args=[application.pk]),
            {"stage": "INTERVIEW", "notes": "Cleared screening"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        application.refresh_from_db()
        self.assertEqual(application.stage, JobApplication.Stage.INTERVIEW)
        self.assertIn("Cleared screening", application.notes)

    def test_schedule_interview_sets_stage(self):
        application = JobApplication.objects.create(
            job=self.job, candidate_name="Asha", email="asha@example.com"
        )
        response = self.client.post(
            reverse("application-schedule-interview", args=[application.pk]),
            {"interview_date": "2026-11-15T10:00:00Z"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        application.refresh_from_db()
        self.assertEqual(application.stage, JobApplication.Stage.INTERVIEW)

    def test_schedule_interview_requires_date(self):
        application = JobApplication.objects.create(
            job=self.job, candidate_name="Asha", email="asha@example.com"
        )
        response = self.client.post(
            reverse("application-schedule-interview", args=[application.pk]),
            {},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_pipeline_groups_by_stage(self):
        JobApplication.objects.create(
            job=self.job, candidate_name="A", email="a@example.com"
        )
        JobApplication.objects.create(
            job=self.job,
            candidate_name="B",
            email="b@example.com",
            stage=JobApplication.Stage.HIRED,
        )
        response = self.client.get(reverse("application-pipeline"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["APPLIED"]), 1)
        self.assertEqual(len(response.data["HIRED"]), 1)


class InterviewSuiteV3Tests(APITestCase):
    def setUp(self):
        from datetime import timedelta

        from django.utils import timezone

        from tenancy.models import Organization

        from .models import CandidateScreening, InterviewSlot

        self.tenant = Organization.objects.create(
            slug="snapdeal", name="Snapdeal", business_unit="Marketplace", accent_color="rose"
        )
        self.other_tenant = Organization.objects.create(
            slug="stellaro", name="Stellaro", business_unit="Retail Brands", accent_color="amber"
        )
        self.hr = make_user("v3hr@example.com", User.Role.HR, tenant=self.tenant)
        self.screening = CandidateScreening.objects.create(
            tenant=self.tenant,
            screened_by=self.hr,
            candidate_name="Asha Verma",
            job_description="Backend Engineer Python Django PostgreSQL Docker",
            resume_text="Python Django developer with Docker experience.",
            fit_score=85,
            matched_skills=["Python", "Django"],
            missing_skills=["Kubernetes"],
            recommendation=CandidateScreening.Recommendation.STRONG_FIT,
        )
        start = timezone.now() + timedelta(days=1)
        self.slot = InterviewSlot.objects.create(
            tenant=self.tenant,
            interviewer_name="Panel",
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            status=InterviewSlot.Status.OPEN,
        )
        self.client.force_authenticate(self.hr)

    def test_slot_double_booking_prevented(self):
        payload = {
            "slot_id": self.slot.pk,
            "screening_id": self.screening.pk,
            "candidate_name": "Asha Verma",
            "candidate_email": "asha@example.com",
        }
        first = self.client.post(reverse("interview-slots"), payload, format="json")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertIn("meet.peopleos.local", first.data["meeting_link"])
        second = self.client.post(reverse("interview-slots"), payload, format="json")
        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)

    def test_voice_screen_flow_and_integrity_flag(self):
        from audits.models import AuditLog

        start = self.client.post(
            reverse("voice-screen-start"),
            {"screening_id": self.screening.pk},
            format="json",
        )
        self.assertEqual(start.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(start.data["questions"]), 5)
        session_id = start.data["id"]
        flag = self.client.post(
            reverse("interview-integrity"),
            {"event": "tab_switch", "detail": "visibility hidden 12s", "session_label": "ScreeningSession"},
            format="json",
        )
        self.assertEqual(flag.status_code, status.HTTP_201_CREATED)
        entry = AuditLog.objects.filter(tool_name="INTEGRITY_FLAG").first()
        self.assertIsNotNone(entry)
        answer = self.client.post(
            reverse("voice-screen-answer"),
            {"session_id": session_id, "answer": "I have used Kubernetes in a small project with Docker compose deployments."},
            format="json",
        )
        self.assertEqual(answer.status_code, status.HTTP_200_OK)
        self.assertEqual(answer.data["current_index"], 1)

    def test_onboarding_quiz_grading_and_tenant_isolation(self):
        from employees.models import OnboardingPlan
        from policies.models import PolicyDocument
        from policies.services import embed

        document = PolicyDocument.objects.create(
            tenant=self.tenant, title="Leave Policy", filename="leave.md", allowed_roles=[]
        )
        for section, text in (
            ("Sec 2.1", "Employees may work from home two days per week with manager approval."),
            ("Sec 3.2", "Casual leave carryover is capped at five days into the next quarter."),
            ("Sec 4.1", "POSH training must be completed within thirty days of joining."),
        ):
            document.chunks.create(
                tenant=self.tenant, section=section, content=text, embedding=embed(text), allowed_roles=[]
            )
        created = self.client.post(
            reverse("onboarding-plans"),
            {"screening_id": self.screening.pk},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        plan = OnboardingPlan.objects.get(pk=created.data["id"])
        self.assertEqual(plan.tenant, self.tenant)
        self.assertEqual(len(plan.quiz), 3)
        correct_answers = [q["answer_index"] for q in plan.quiz]
        graded = self.client.post(
            reverse("onboarding-quiz"),
            {"plan_id": plan.pk, "answers": correct_answers},
            format="json",
        )
        self.assertEqual(graded.status_code, status.HTTP_200_OK)
        self.assertEqual(graded.data["quiz_score"], 3)
        other = self.client.get(
            reverse("onboarding-plans"),
            HTTP_X_TENANT_SLUG="stellaro",
        )
        self.assertEqual(len(other.data), 0)

    def test_employee_can_book_and_cancel_own_meeting(self):
        from .models import InterviewSlot

        employee = make_user("meet_emp@example.com", User.Role.EMPLOYEE, tenant=self.tenant)
        self.client.force_authenticate(employee)
        booked = self.client.post(
            reverse("meetings-book"),
            {"slot_id": self.slot.pk, "candidate_name": "Emp", "candidate_email": employee.email},
            format="json",
        )
        self.assertEqual(booked.status_code, status.HTTP_201_CREATED)
        mine = self.client.get(reverse("meetings-mine"))
        self.assertEqual(len(mine.data), 1)
        cancelled = self.client.post(
            reverse("meetings-cancel", kwargs={"pk": booked.data["id"]}), {}, format="json"
        )
        self.assertEqual(cancelled.status_code, status.HTTP_200_OK)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.status, InterviewSlot.Status.OPEN)
        mine_after = self.client.get(reverse("meetings-mine"))
        self.assertEqual(len(mine_after.data), 0)

    def test_meeting_booking_writes_single_semantic_audit_row(self):
        from audits.models import AuditLog

        response = self.client.post(
            reverse("meetings-book"),
            {
                "slot_id": self.slot.pk,
                "candidate_name": "Asha Verma",
                "candidate_email": "asha@example.com",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(AuditLog.objects.filter(tool_name="interview_booking").count(), 1)
        self.assertEqual(
            AuditLog.objects.filter(
                action="CREATE", description__startswith="POST /api/meetings/book/"
            ).count(),
            0,
        )

    def test_recent_activity_meeting_cancellation_is_grammatical(self):
        from report.views import _human_recent_activity

        booked = self.client.post(
            reverse("meetings-book"),
            {
                "slot_id": self.slot.pk,
                "candidate_name": "Asha Verma",
                "candidate_email": "asha@example.com",
            },
            format="json",
        )
        cancelled = self.client.post(
            reverse("meetings-cancel", kwargs={"pk": booked.data["id"]}),
            {},
            format="json",
        )
        self.assertEqual(cancelled.status_code, status.HTTP_200_OK)
        texts = [entry["description"] for entry in _human_recent_activity(tenant=self.tenant)]
        self.assertTrue(
            any(text.endswith("cancelled a scheduled meeting") for text in texts), texts
        )
        joined = " ".join(texts)
        self.assertNotIn("was Scheduled Meeting cancelled by", joined)
        self.assertNotIn("@", joined)

    def test_idempotent_booking_replays_cached_response(self):
        from .models import InterviewSlot, ScheduledInterview

        payload = {
            "slot_id": self.slot.pk,
            "candidate_name": "Asha Verma",
            "candidate_email": "asha@example.com",
        }
        headers = {"HTTP_IDEMPOTENCY_KEY": "booking-key-1"}
        first = self.client.post(
            reverse("meetings-book"), payload, format="json", **headers
        )
        second = self.client.post(
            reverse("meetings-book"), payload, format="json", **headers
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)
        self.assertEqual(second.status_code, status.HTTP_201_CREATED, second.data)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(ScheduledInterview.objects.count(), 1)
        other = InterviewSlot.objects.create(
            tenant=self.tenant,
            interviewer_name="Panel 2",
            starts_at=self.slot.starts_at,
            ends_at=self.slot.ends_at,
        )
        mismatch = self.client.post(
            reverse("meetings-book"),
            {
                "slot_id": other.pk,
                "candidate_name": "Asha Verma",
                "candidate_email": "asha@example.com",
            },
            format="json",
            **headers,
        )
        self.assertEqual(mismatch.status_code, status.HTTP_409_CONFLICT)

    def test_employee_forbidden_on_hr_endpoints(self):
        employee = make_user(
            "guard_emp@example.com", User.Role.EMPLOYEE, tenant=self.tenant
        )
        self.client.force_authenticate(employee)
        slots = self.client.post(
            reverse("interview-slots"), {"slot_id": self.slot.pk}, format="json"
        )
        self.assertEqual(slots.status_code, status.HTTP_403_FORBIDDEN)
        screen = self.client.post(
            reverse("recruiting-screen"),
            {"job_description": "Python", "resume_text": "Python developer"},
            format="json",
        )
        self.assertEqual(screen.status_code, status.HTTP_403_FORBIDDEN)
        voice = self.client.post(
            reverse("voice-screen-start"),
            {"screening_id": self.screening.pk},
            format="json",
        )
        self.assertEqual(voice.status_code, status.HTTP_403_FORBIDDEN)


class ConcurrentSlotBookingTests(TransactionTestCase):
    def setUp(self):
        from datetime import timedelta

        from django.utils import timezone

        from .models import InterviewSlot

        self.tenant = Organization.objects.create(slug="snapdeal", name="Snapdeal")
        self.hr = make_user("concurrent_hr@example.com", User.Role.HR, tenant=self.tenant)
        start = timezone.now() + timedelta(days=2)
        self.slot = InterviewSlot.objects.create(
            tenant=self.tenant,
            interviewer_name="Panel",
            starts_at=start,
            ends_at=start + timedelta(hours=1),
        )

    def test_concurrent_bookings_yield_one_winner(self):
        from concurrent.futures import ThreadPoolExecutor

        from django.db import connection, connections

        from .interviews import book_slot_atomic
        from .models import ScheduledInterview

        if connection.vendor == "sqlite":
            self.skipTest("SQLite shared-cache cannot exercise row-level concurrency")

        def attempt(index):
            from django.db.utils import OperationalError

            try:
                booking, _error = book_slot_atomic(
                    self.slot.pk,
                    None,
                    f"Candidate {index}",
                    f"candidate{index}@example.com",
                    self.hr,
                    self.tenant,
                )
                return booking is not None
            except OperationalError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, range(2)))
        self.assertEqual(sum(1 for result in results if result), 1)
        self.assertEqual(ScheduledInterview.objects.count(), 1)


class CandidateInterviewPortalTests(APITestCase):
    def setUp(self):
        self.tenant = Organization.objects.create(
            slug="snapdeal", name="Snapdeal", business_unit="Marketplace", accent_color="rose"
        )
        self.hr = make_user("portal_hr@example.com", User.Role.HR, tenant=self.tenant)
        self.screening = CandidateScreening.objects.create(
            tenant=self.tenant,
            screened_by=self.hr,
            candidate_name="Asha Verma",
            job_description="Backend engineer with Python and Django experience",
            matched_skills=["Python"],
            missing_skills=["Docker"],
            fit_score=82,
            recommendation=CandidateScreening.Recommendation.STRONG_FIT,
        )
        self.client.force_authenticate(self.hr)

    def _send_link(self, scheduled_at=None):
        scheduled_at = scheduled_at or (timezone.now() + timedelta(hours=4))
        return self.client.post(
            reverse("ai-interview-link"),
            {
                "screening_id": self.screening.pk,
                "candidate_email": "asha@example.com",
                "scheduled_at": scheduled_at.isoformat(),
            },
            format="json",
        )

    def test_hr_sends_ai_interview_link(self):
        from integrations.models import EmailLog

        response = self._send_link()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        invite = CandidateInterviewInvite.objects.get(pk=response.data["id"])
        self.assertIn(invite.token, response.data["link"])
        self.assertEqual(invite.expires_at - invite.scheduled_at, timedelta(minutes=30))
        self.assertTrue(
            EmailLog.objects.filter(event_type="candidate.ai_interview_invited").exists()
        )

    def test_employee_cannot_send_link(self):
        self.client.force_authenticate(
            make_user("plain@example.com", User.Role.EMPLOYEE, tenant=self.tenant)
        )
        response = self._send_link()
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_candidate_flow_email_gate_and_window(self):
        invite_id = self._send_link().data["id"]
        invite = CandidateInterviewInvite.objects.get(pk=invite_id)
        self.client.force_authenticate(None)
        info = self.client.get(
            reverse("candidate-interview-info", kwargs={"token": invite.token})
        )
        self.assertEqual(info.status_code, status.HTTP_200_OK)
        self.assertEqual(info.data["state"], "upcoming")
        early = self.client.post(
            reverse("candidate-interview-start", kwargs={"token": invite.token}),
            {"email": "asha@example.com"},
            format="json",
        )
        self.assertEqual(early.status_code, status.HTTP_403_FORBIDDEN)
        invite.scheduled_at = timezone.now() - timedelta(minutes=1)
        invite.expires_at = timezone.now() + timedelta(minutes=29)
        invite.save(update_fields=["scheduled_at", "expires_at"])
        wrong = self.client.post(
            reverse("candidate-interview-start", kwargs={"token": invite.token}),
            {"email": "other@example.com"},
            format="json",
        )
        self.assertEqual(wrong.status_code, status.HTTP_403_FORBIDDEN)
        started = self.client.post(
            reverse("candidate-interview-start", kwargs={"token": invite.token}),
            {"email": "asha@example.com"},
            format="json",
        )
        self.assertEqual(started.status_code, status.HTTP_200_OK, started.data)
        payload = started.data
        rounds = 0
        while not payload["done"] and rounds < 8:
            answered = self.client.post(
                reverse("candidate-interview-answer", kwargs={"token": invite.token}),
                {
                    "email": "asha@example.com",
                    "answer": "In my last role I built a Django REST service with PostgreSQL and Docker, improving checkout latency by forty percent.",
                },
                format="json",
            )
            self.assertEqual(answered.status_code, status.HTTP_200_OK, answered.data)
            payload = answered.data
            rounds += 1
        self.assertTrue(payload["done"])
        invite.refresh_from_db()
        self.assertEqual(invite.status, CandidateInterviewInvite.Status.COMPLETED)
        self.assertEqual(invite.session.status, "COMPLETED")

    def test_link_expires_after_thirty_minutes(self):
        invite_id = self._send_link().data["id"]
        invite = CandidateInterviewInvite.objects.get(pk=invite_id)
        invite.scheduled_at = timezone.now() - timedelta(minutes=40)
        invite.expires_at = timezone.now() - timedelta(minutes=10)
        invite.save(update_fields=["scheduled_at", "expires_at"])
        self.client.force_authenticate(None)
        response = self.client.post(
            reverse("candidate-interview-start", kwargs={"token": invite.token}),
            {"email": "asha@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_410_GONE)


class GoogleCalendarAndMeetingVisibilityTests(APITestCase):
    def setUp(self):
        from datetime import timedelta

        from django.utils import timezone

        from .models import InterviewSlot

        self.tenant = Organization.objects.create(slug="snapdeal", name="Snapdeal")
        self.hr = make_user("gcal_hr@example.com", User.Role.HR, tenant=self.tenant)
        self.employee = make_user(
            "gcal_emp@example.com", User.Role.EMPLOYEE, tenant=self.tenant
        )
        start = timezone.now() + timedelta(days=1)
        self.slot = InterviewSlot.objects.create(
            tenant=self.tenant,
            interviewer_name="Panel",
            starts_at=start,
            ends_at=start + timedelta(hours=1),
        )

    def test_connect_requires_google_config(self):
        self.client.force_authenticate(self.employee)
        with self.settings(
            GOOGLE_OAUTH={"CLIENT_ID": "", "CLIENT_SECRET": "", "REDIRECT_URI": ""}
        ):
            status_response = self.client.get(reverse("google-calendar-status"))
            connect = self.client.get(reverse("google-calendar-connect"))
        self.assertEqual(status_response.status_code, status.HTTP_200_OK)
        self.assertFalse(status_response.data["configured"])
        self.assertEqual(connect.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

    def test_disconnect_removes_credential(self):
        from .models import GoogleCalendarCredential

        credential = GoogleCalendarCredential.objects.create(
            user=self.employee,
            tenant=self.tenant,
            access_token="token",
            connected_email="gcal_emp@example.com",
        )
        self.client.force_authenticate(self.employee)
        response = self.client.post(reverse("google-calendar-disconnect"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(
            GoogleCalendarCredential.objects.filter(pk=credential.pk).exists()
        )

    def test_booking_creates_google_event(self):
        from unittest.mock import patch

        from .models import GoogleCalendarCredential, ScheduledInterview

        GoogleCalendarCredential.objects.create(
            user=self.employee, tenant=self.tenant, access_token="token"
        )
        self.client.force_authenticate(self.employee)
        with patch(
            "jobs.google_calendar.create_calendar_event",
            return_value=("evt-1", "https://calendar.google.com/evt"),
        ) as mocked:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    reverse("meetings-book"),
                    {
                        "slot_id": self.slot.pk,
                        "candidate_name": "Emp",
                        "candidate_email": self.employee.email,
                    },
                    format="json",
                )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        mocked.assert_called_once()
        self.assertEqual(ScheduledInterview.objects.get().google_event_id, "evt-1")

    def test_employee_cannot_see_all_meetings_but_hr_can(self):
        self.client.force_authenticate(self.employee)
        booked = self.client.post(
            reverse("meetings-book"),
            {
                "slot_id": self.slot.pk,
                "candidate_name": "Emp",
                "candidate_email": self.employee.email,
            },
            format="json",
        )
        self.assertEqual(booked.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            self.client.get(reverse("meetings-all")).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.client.force_authenticate(self.hr)
        response = self.client.get(reverse("meetings-all"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
