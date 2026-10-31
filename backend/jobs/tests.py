from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from employees.models import Department

from .models import JobApplication, JobPosting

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
