from django.db.models import Count
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from audits.utils import log_action
from config.permissions import IsAdminOrHRorReadOnly
from integrations.n8n import emit_event

from .models import JobApplication, JobPosting
from .serializers import (
    JobApplicationSerializer,
    JobPostingSerializer,
    StageMoveSerializer,
)


class JobPostingViewSet(viewsets.ModelViewSet):
    queryset = JobPosting.objects.select_related("department", "posted_by").all()
    serializer_class = JobPostingSerializer
    permission_classes = [IsAdminOrHRorReadOnly]
    filterset_fields = ["status", "department", "employment_type", "is_remote"]
    search_fields = ["title", "description", "location"]
    ordering_fields = ["created_at", "closing_date", "title"]

    def perform_create(self, serializer):
        job = serializer.save(posted_by=self.request.user)
        log_action(
            self.request,
            action="CREATE",
            model_name="JobPosting",
            object_id=job.pk,
            description=f"Job posting created: {job.title}",
        )

    @action(detail=True, methods=["get"])
    def applications(self, request, pk=None):
        job = self.get_object()
        serializer = JobApplicationSerializer(job.applications.all(), many=True)
        return Response(serializer.data)

    @action(detail=False, methods=["get"], permission_classes=[AllowAny])
    def public(self, request):
        """Open positions for the public careers page."""
        jobs = self.get_queryset().filter(status=JobPosting.Status.OPEN)
        return Response(JobPostingSerializer(jobs, many=True).data)

    @action(detail=False, methods=["get"])
    def stats(self, request):
        qs = self.get_queryset()
        pipeline = list(
            JobApplication.objects.values("stage").annotate(count=Count("id")).order_by("stage")
        )
        return Response(
            {
                "total_jobs": qs.count(),
                "open_jobs": qs.filter(status=JobPosting.Status.OPEN).count(),
                "total_applications": JobApplication.objects.count(),
                "hired": JobApplication.objects.filter(stage=JobApplication.Stage.HIRED).count(),
                "pipeline": pipeline,
            }
        )


class JobApplicationViewSet(viewsets.ModelViewSet):
    queryset = JobApplication.objects.select_related("job").all()
    serializer_class = JobApplicationSerializer
    permission_classes = [IsAdminOrHRorReadOnly]
    filterset_fields = ["stage", "job", "source"]
    search_fields = ["candidate_name", "email", "job__title"]
    ordering_fields = ["applied_at", "rating", "stage"]

    def perform_create(self, serializer):
        application = serializer.save()
        log_action(
            self.request,
            action="CREATE",
            model_name="JobApplication",
            object_id=application.pk,
            description=f"Application from {application.candidate_name} for {application.job.title}",
        )
        emit_event(
            "job.application_received",
            {
                "application_id": application.pk,
                "job_id": application.job_id,
                "job_title": application.job.title,
                "candidate_name": application.candidate_name,
                "candidate_email": application.email,
                "candidate_phone": application.phone,
                "resume_url": application.resume_url,
                "source": application.source,
                "notes": application.notes,
            },
        )

    @action(detail=True, methods=["post"])
    def move_stage(self, request, pk=None):
        application = self.get_object()
        serializer = StageMoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application.stage = serializer.validated_data["stage"]
        notes = serializer.validated_data.get("notes")
        if notes:
            application.notes = (application.notes + "\n" + notes).strip()
        application.save()
        log_action(
            request,
            action="UPDATE",
            model_name="JobApplication",
            object_id=application.pk,
            description=f"{application.candidate_name} moved to {application.stage}",
        )
        emit_event(
            "job.application_stage_changed",
            {
                "application_id": application.pk,
                "job_title": application.job.title,
                "candidate_name": application.candidate_name,
                "candidate_email": application.email,
                "stage": application.stage,
            },
        )
        return Response(JobApplicationSerializer(application).data)

    @action(detail=True, methods=["post"])
    def schedule_interview(self, request, pk=None):
        application = self.get_object()
        when = request.data.get("interview_date")
        if not when:
            return Response({"detail": "interview_date is required."}, status=400)
        application.interview_date = when
        application.stage = JobApplication.Stage.INTERVIEW
        application.save()
        return Response(JobApplicationSerializer(application).data)

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated])
    def pipeline(self, request):
        data = {}
        for stage, label in JobApplication.Stage.choices:
            data[stage] = JobApplicationSerializer(
                self.get_queryset().filter(stage=stage), many=True
            ).data
        return Response(data)
