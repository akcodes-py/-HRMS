from django.db.models import Count
from rest_framework import viewsets
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from config.throttling import LocalAnonRateThrottle

from audits.utils import log_action, mark_audit_logged
from config.permissions import IsAdminOrHRorReadOnly
from integrations.n8n import emit_event

from .models import CandidateScreening, JobApplication, JobPosting
from .screening import screen_candidate
from .serializers import (
    CandidateScreeningSerializer,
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


class RecruitingScreenView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from core.idempotency import idempotent_response

        return idempotent_response(
            request, "screen-resume", lambda: self._screen(request)
        )

    def _screen(self, request):
        from rest_framework import status as http_status

        from audits.models import AuditLog
        from integrations.emitter import emit_webhook_event
        from tenancy.utils import get_tenant

        if request.user.role not in ("HR", "ADMIN") and not request.user.is_admin:
            log_action(
                request,
                action="AI_TOOL_CALL",
                model_name="CandidateScreening",
                description="Recruiting screen blocked for role",
                user=request.user,
                tenant=getattr(request.user, "tenant", None),
                audit_status=AuditLog.Status.BLOCKED,
                tool_name="recruiting_screen",
                reason="role_not_allowed",
                metadata={"source": "recruiting"},
            )
            return Response(
                {"detail": "Only HR and Admin can screen candidates."},
                status=http_status.HTTP_403_FORBIDDEN,
            )
        job_description = (request.data.get("job_description") or "").strip()
        resume_text = (request.data.get("resume_text") or "").strip()
        candidate_name = (request.data.get("candidate_name") or "").strip()
        upload = request.FILES.get("resume_file")
        if upload is not None and not resume_text:
            from policies.views import _extract_text

            resume_text = _extract_text(upload).strip()
        if not job_description or not resume_text:
            return Response(
                {"detail": "Both job_description and resume_text are required."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )
        result = screen_candidate(job_description, resume_text)
        tenant = get_tenant(request=request)
        screening = CandidateScreening.objects.create(
            tenant=tenant,
            screened_by=request.user,
            candidate_name=candidate_name,
            job_description=job_description,
            resume_text=resume_text,
            fit_score=result["fit_score"],
            matched_skills=result["matched_skills"],
            missing_skills=result["missing_skills"],
            evidence_quotes=result["evidence_quotes"],
            interview_questions=result["interview_questions"],
            recommendation=result["recommendation"],
        )
        log_action(
            request,
            action="RESUME_SCREENED",
            model_name="CandidateScreening",
            object_id=screening.pk,
            description=f"Candidate screened: fit {screening.fit_score} ({screening.recommendation})",
            user=request.user,
            tenant=tenant,
            audit_status=AuditLog.Status.ALLOWED,
            tool_name="recruiting_screen",
            metadata={"source": "recruiting", "fit_score": screening.fit_score},
        )
        if screening.recommendation == CandidateScreening.Recommendation.STRONG_FIT:
            emit_webhook_event(
                "candidate.shortlisted",
                {
                    "screening_id": screening.pk,
                    "candidate_name": screening.candidate_name,
                    "fit_score": screening.fit_score,
                    "recommendation": screening.recommendation,
                },
                tenant=tenant,
            )
            from services.email_service import send_candidate_shortlisted

            candidate_email = (request.data.get("candidate_email") or "").strip()
            recipient = candidate_email or (screening.screened_by.email if screening.screened_by else "")
            if recipient:
                send_candidate_shortlisted(
                    tenant, recipient, screening.candidate_name, screening.fit_score
                )
        return Response(
            CandidateScreeningSerializer(screening).data,
            status=http_status.HTTP_201_CREATED,
        )

    def get(self, request):
        from tenancy.utils import get_tenant

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=403)
        tenant = get_tenant(request=request)
        queryset = CandidateScreening.objects.filter(tenant=tenant)
        return Response(CandidateScreeningSerializer(queryset[:50], many=True).data)


def _hr_only(request):
    return request.user.role in ("HR", "ADMIN") or request.user.is_admin


def _session_payload(session):
    return {
        "id": session.pk,
        "candidate_name": session.candidate_name,
        "questions": session.questions,
        "answers": session.answers,
        "transcript": session.transcript,
        "current_index": session.current_index,
        "status": session.status,
        "technical_score": session.technical_score,
        "clarity_score": session.clarity_score,
        "evidence_quotes": session.evidence_quotes,
        "recommendation": session.recommendation,
    }


class VoiceScreenView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from rest_framework import status as http_status

        from tenancy.utils import get_tenant

        from .interviews import build_voice_questions
        from .models import ScreeningSession

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=http_status.HTTP_403_FORBIDDEN)
        screening_id = request.data.get("screening_id")
        tenant = get_tenant(request=request)
        screening = CandidateScreening.objects.filter(pk=screening_id, tenant=tenant).first()
        if screening is None:
            return Response({"detail": "Screening not found."}, status=http_status.HTTP_404_NOT_FOUND)
        session = ScreeningSession.objects.create(
            tenant=tenant,
            screening=screening,
            candidate_name=screening.candidate_name,
            questions=build_voice_questions(screening),
        )
        from services.email_service import send_stage1_invite

        recipient = screening.screened_by.email if screening.screened_by else request.user.email
        send_stage1_invite(tenant, recipient, screening.candidate_name)
        return Response(_session_payload(session), status=http_status.HTTP_201_CREATED)


class VoiceAnswerView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from django.utils import timezone
        from rest_framework import status as http_status

        from integrations.emitter import emit_webhook_event
        from tenancy.utils import get_tenant

        from .interviews import score_voice_session
        from .models import ScreeningSession

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=http_status.HTTP_403_FORBIDDEN)
        session = ScreeningSession.objects.filter(
            pk=request.data.get("session_id"), tenant=get_tenant(request=request)
        ).first()
        if session is None:
            return Response({"detail": "Session not found."}, status=http_status.HTTP_404_NOT_FOUND)
        answer = (request.data.get("answer") or "").strip()
        questions = session.questions or []
        index = session.current_index
        current = questions[index] if index < len(questions) else {}
        answers = list(session.answers or [])
        answers.append(
            {
                "question": current.get("text", ""),
                "kind": current.get("kind", ""),
                "skill": current.get("skill", ""),
                "answer": answer,
            }
        )
        transcript = list(session.transcript or [])
        transcript.append({"speaker": "interviewer", "text": current.get("text", "")})
        transcript.append({"speaker": "candidate", "text": answer})
        session.answers = answers
        session.transcript = transcript
        followup = None
        if len(answer.split()) < 8 and session.followups_used < 1 and index < len(questions):
            followup = f"Could you expand on that? Give a concrete example related to {current.get('skill') or 'your experience'}."
            session.followups_used += 1
            transcript.append({"speaker": "interviewer", "text": followup})
            session.transcript = transcript
        session.current_index = index + 1
        if session.current_index >= len(questions):
            scores = score_voice_session(session)
            session.technical_score = scores["technical_score"]
            session.clarity_score = scores["clarity_score"]
            session.evidence_quotes = scores["evidence_quotes"]
            session.recommendation = scores["recommendation"]
            session.status = ScreeningSession.Status.COMPLETED
            session.completed_at = timezone.now()
            session.save()
            emit_webhook_event(
                "candidate.screened",
                {
                    "session_id": session.pk,
                    "candidate_name": session.candidate_name,
                    "technical_score": session.technical_score,
                    "clarity_score": session.clarity_score,
                    "recommendation": session.recommendation,
                },
                tenant=session.tenant,
            )
        else:
            session.save()
        payload = _session_payload(session)
        payload["followup"] = followup
        return Response(payload)


class VoiceSessionsListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from tenancy.utils import get_tenant

        from .models import ScreeningSession

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=403)
        tenant = get_tenant(request=request)
        queryset = ScreeningSession.objects.filter(tenant=tenant)
        screening_id = request.query_params.get("screening_id")
        if screening_id:
            queryset = queryset.filter(screening_id=screening_id)
        return Response([_session_payload(s) for s in queryset[:20]])


class TechnicalSessionsListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from tenancy.utils import get_tenant

        from .models import TechnicalVideoSession

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=403)
        tenant = get_tenant(request=request)
        queryset = TechnicalVideoSession.objects.filter(tenant=tenant)
        screening_id = request.query_params.get("screening_id")
        if screening_id:
            queryset = queryset.filter(screening_id=screening_id)
        return Response(
            [
                {
                    "id": s.pk,
                    "candidate_name": s.candidate_name,
                    "task_prompt": s.task_prompt,
                    "code_answer": s.code_answer,
                    "video_path": s.video_path,
                    "integrity_flags": s.integrity_flags,
                    "technical_score": s.technical_score,
                    "communication_score": s.communication_score,
                    "recommendation": s.recommendation,
                    "status": s.status,
                }
                for s in queryset[:20]
            ]
        )


class IntegrityFlagView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from rest_framework import status as http_status

        from .interviews import log_integrity_flag

        event = (request.data.get("event") or "tab_switch").strip()
        detail = (request.data.get("detail") or "").strip()
        label = request.data.get("session_label") or "InterviewSession"
        log_integrity_flag(request.user, getattr(request.user, "tenant", None), label, event, detail)
        return Response({"detail": "Integrity flag recorded."}, status=http_status.HTTP_201_CREATED)


class TechnicalSessionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from rest_framework import status as http_status

        from tenancy.utils import get_tenant

        from .interviews import build_task_prompt
        from .models import TechnicalVideoSession

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=http_status.HTTP_403_FORBIDDEN)
        tenant = get_tenant(request=request)
        screening = CandidateScreening.objects.filter(
            pk=request.data.get("screening_id"), tenant=tenant
        ).first()
        if screening is None:
            return Response({"detail": "Screening not found."}, status=http_status.HTTP_404_NOT_FOUND)
        session = TechnicalVideoSession.objects.create(
            tenant=tenant,
            screening=screening,
            candidate_name=screening.candidate_name,
            task_prompt=build_task_prompt(screening),
        )
        from services.email_service import send_stage2_invite

        recipient = screening.screened_by.email if screening.screened_by else request.user.email
        send_stage2_invite(tenant, recipient, screening.candidate_name)
        return Response(
            {
                "id": session.pk,
                "candidate_name": session.candidate_name,
                "task_prompt": session.task_prompt,
                "status": session.status,
            },
            status=http_status.HTTP_201_CREATED,
        )


class TechnicalSubmitView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from django.utils import timezone
        from rest_framework import status as http_status

        from .interviews import log_integrity_flag, score_technical_session
        from .models import TechnicalVideoSession
        from tenancy.utils import get_tenant

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=http_status.HTTP_403_FORBIDDEN)
        session = TechnicalVideoSession.objects.filter(
            pk=request.data.get("session_id"), tenant=get_tenant(request=request)
        ).first()
        if session is None:
            return Response({"detail": "Session not found."}, status=http_status.HTTP_404_NOT_FOUND)
        session.code_answer = request.data.get("code_answer") or ""
        session.video_path = request.data.get("video_path") or ""
        flags = request.data.get("integrity_flags") or []
        session.integrity_flags = flags
        for flag in flags:
            log_integrity_flag(
                request.user,
                session.tenant,
                "TechnicalVideoSession",
                str(flag.get("event", "integrity")) if isinstance(flag, dict) else str(flag),
                str(flag.get("detail", "")) if isinstance(flag, dict) else "",
            )
        scores = score_technical_session(session, session.code_answer)
        session.technical_score = scores["technical_score"]
        session.communication_score = scores["communication_score"]
        session.recommendation = scores["recommendation"]
        session.status = TechnicalVideoSession.Status.COMPLETED
        session.completed_at = timezone.now()
        session.save()
        return Response(
            {
                "id": session.pk,
                "technical_score": session.technical_score,
                "communication_score": session.communication_score,
                "recommendation": session.recommendation,
                "status": session.status,
                "integrity_flags": session.integrity_flags,
            }
        )


class InterviewSlotsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from tenancy.utils import get_tenant

        from .models import InterviewSlot

        tenant = get_tenant(request=request)
        slots = InterviewSlot.objects.filter(tenant=tenant, status=InterviewSlot.Status.OPEN)
        return Response(
            [
                {
                    "id": slot.pk,
                    "interviewer_name": slot.interviewer_name,
                    "starts_at": slot.starts_at.isoformat(),
                    "ends_at": slot.ends_at.isoformat(),
                    "status": slot.status,
                }
                for slot in slots[:50]
            ]
        )

    def post(self, request):
        from rest_framework import status as http_status

        from tenancy.utils import get_tenant

        from .interviews import book_slot_atomic

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=http_status.HTTP_403_FORBIDDEN)
        tenant = get_tenant(request=request)
        screening = CandidateScreening.objects.filter(
            pk=request.data.get("screening_id"), tenant=tenant
        ).first()
        booking, error = book_slot_atomic(
            request.data.get("slot_id"),
            screening,
            (request.data.get("candidate_name") or "").strip(),
            (request.data.get("candidate_email") or "").strip(),
            request.user,
            tenant,
        )
        if booking is None:
            return Response({"detail": error}, status=http_status.HTTP_409_CONFLICT)
        mark_audit_logged(request)
        return Response(
            {
                "id": booking.pk,
                "slot_id": booking.slot_id,
                "candidate_name": booking.candidate_name,
                "meeting_link": booking.meeting_link,
                "starts_at": booking.slot.starts_at.isoformat(),
                "calendar": booking.calendar_payload,
            },
            status=http_status.HTTP_201_CREATED,
        )


class OfferLetterView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from rest_framework import status as http_status

        from audits.models import AuditLog
        from tenancy.utils import get_tenant

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=http_status.HTTP_403_FORBIDDEN)
        tenant = get_tenant(request=request)
        screening = CandidateScreening.objects.filter(
            pk=request.data.get("screening_id"), tenant=tenant
        ).first()
        if screening is None:
            return Response({"detail": "Screening not found."}, status=http_status.HTTP_404_NOT_FOUND)
        candidate_email = (request.data.get("candidate_email") or "").strip()
        if not candidate_email:
            return Response({"detail": "candidate_email is required."}, status=http_status.HTTP_400_BAD_REQUEST)
        from services.email_service import send_offer_letter

        send_offer_letter(tenant, candidate_email, screening.candidate_name)
        log_action(
            request,
            action="OTHER",
            model_name="CandidateScreening",
            object_id=screening.pk,
            description=f"Offer letter sent to {screening.candidate_name}",
            user=request.user,
            tenant=tenant,
            audit_status=AuditLog.Status.ACTION_EXECUTED,
            tool_name="offer_letter",
            metadata={"source": "hitl_offer", "candidate_email": candidate_email},
        )
        return Response(
            {"detail": "Offer letter sent.", "candidate_email": candidate_email},
            status=http_status.HTTP_201_CREATED,
        )


class OnboardingPlanView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from rest_framework import status as http_status

        from employees.models import OnboardingPlan
        from integrations.emitter import emit_webhook_event
        from tenancy.utils import get_tenant

        from .interviews import build_onboarding_checklist, build_quiz, learning_tasks_for

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=http_status.HTTP_403_FORBIDDEN)
        tenant = get_tenant(request=request)
        screening = CandidateScreening.objects.filter(
            pk=request.data.get("screening_id"), tenant=tenant
        ).first()
        if screening is None:
            return Response({"detail": "Screening not found."}, status=http_status.HTTP_404_NOT_FOUND)
        quiz = build_quiz(tenant)
        plan = OnboardingPlan.objects.create(
            tenant=tenant,
            candidate_name=screening.candidate_name,
            checklist=build_onboarding_checklist(tenant),
            quiz=quiz,
            quiz_total=len(quiz),
            learning_tasks=learning_tasks_for(screening),
        )
        emit_webhook_event(
            "employee.hired",
            {
                "onboarding_plan_id": plan.pk,
                "candidate_name": plan.candidate_name,
                "tenant": tenant.slug if tenant else "",
            },
            tenant=tenant,
        )
        from services.email_service import send_onboarding_welcome

        candidate_email = (request.data.get("candidate_email") or "").strip()
        recipient = candidate_email or request.user.email
        send_onboarding_welcome(
            tenant,
            recipient,
            plan.candidate_name,
            [item.get("label", "") for item in (plan.checklist or [])],
        )
        return Response(_onboarding_payload(plan), status=http_status.HTTP_201_CREATED)

    def get(self, request):
        from employees.models import OnboardingPlan
        from tenancy.utils import get_tenant

        tenant = get_tenant(request=request)
        plans = OnboardingPlan.objects.filter(tenant=tenant)[:20]
        return Response([_onboarding_payload(plan) for plan in plans])


def _onboarding_payload(plan):
    return {
        "id": plan.pk,
        "candidate_name": plan.candidate_name,
        "checklist": plan.checklist,
        "quiz": [
            {
                "question": q.get("question", ""),
                "options": q.get("options", []),
                "citation": q.get("citation", ""),
            }
            for q in (plan.quiz or [])
        ],
        "quiz_score": plan.quiz_score,
        "quiz_total": plan.quiz_total,
        "learning_tasks": plan.learning_tasks,
    }


def _booking_payload(booking):
    return {
        "id": booking.pk,
        "slot_id": booking.slot_id,
        "candidate_name": booking.candidate_name,
        "candidate_email": booking.candidate_email,
        "title": booking.title,
        "meeting_link": booking.meeting_link,
        "starts_at": booking.slot.starts_at.isoformat(),
        "ends_at": booking.slot.ends_at.isoformat(),
        "interviewer_name": booking.slot.interviewer_name,
        "booked_by_email": booking.booked_by.email if booking.booked_by else "",
    }


class MyMeetingsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.db.models import Q

        from tenancy.utils import get_tenant

        from .models import ScheduledInterview

        tenant = get_tenant(request=request)
        queryset = ScheduledInterview.objects.filter(tenant=tenant).filter(
            Q(booked_by=request.user) | Q(candidate_email__iexact=request.user.email)
        )
        return Response([_booking_payload(b) for b in queryset[:50]])


class AllMeetingsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from tenancy.utils import get_tenant

        from .models import ScheduledInterview

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=403)
        tenant = get_tenant(request=request)
        queryset = ScheduledInterview.objects.filter(tenant=tenant)
        return Response([_booking_payload(b) for b in queryset[:100]])


class BookMeetingView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from core.idempotency import idempotent_response

        return idempotent_response(request, "book-slot", lambda: self._book(request))

    def _book(self, request):
        from rest_framework import status as http_status

        from tenancy.utils import get_tenant

        from .interviews import book_slot_atomic

        tenant = get_tenant(request=request)
        candidate_email = (request.data.get("candidate_email") or request.user.email).strip()
        candidate_name = (request.data.get("candidate_name") or request.user.full_name).strip()
        booking, error = book_slot_atomic(
            request.data.get("slot_id"),
            None,
            candidate_name,
            candidate_email,
            request.user,
            tenant,
            title=(request.data.get("title") or "").strip(),
        )
        if booking is None:
            return Response({"detail": error}, status=http_status.HTTP_409_CONFLICT)
        mark_audit_logged(request)
        return Response(_booking_payload(booking), status=http_status.HTTP_201_CREATED)


class CancelMeetingView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        from core.idempotency import idempotent_response

        return idempotent_response(request, "cancel-slot", lambda: self._cancel(request, pk))

    def _cancel(self, request, pk):
        from rest_framework import status as http_status

        from audits.models import AuditLog
        from tenancy.utils import get_tenant

        from .models import InterviewSlot, ScheduledInterview

        tenant = get_tenant(request=request)
        booking = ScheduledInterview.objects.filter(pk=pk, tenant=tenant).first()
        if booking is None:
            return Response({"detail": "Booking not found."}, status=http_status.HTTP_404_NOT_FOUND)
        is_owner = booking.booked_by_id == request.user.pk or (
            booking.candidate_email or ""
        ).lower() == (request.user.email or "").lower()
        if not is_owner and not _hr_only(request):
            return Response({"detail": "You can only cancel your own meetings."}, status=http_status.HTTP_403_FORBIDDEN)
        slot = booking.slot
        event_id = booking.google_event_id
        booker_id = booking.booked_by_id
        booking.delete()
        slot.status = InterviewSlot.Status.OPEN
        slot.save(update_fields=["status"])
        from django.db import transaction

        from .google_calendar import remove_booking_event

        transaction.on_commit(lambda: remove_booking_event(booker_id, event_id))
        emit_event(
            "interview.cancelled",
            {"booking_id": pk, "slot_id": slot.pk, "email": request.user.email},
            tenant=tenant,
        )
        log_action(
            request,
            action="SLOT_CANCELLED",
            model_name="ScheduledInterview",
            object_id=pk,
            description=f"Meeting cancelled by {request.user.email}",
            user=request.user,
            tenant=tenant,
            audit_status=AuditLog.Status.ALLOWED,
            tool_name="meeting_cancelled",
            reason="cancelled_by_user",
            metadata={"source": "credmeet"},
        )
        return Response({"detail": "Meeting cancelled. Slot reopened."})


class SendAIInterviewLinkView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from datetime import datetime

        from django.utils import timezone
        from rest_framework import status as http_status

        from audits.models import AuditLog
        from services.email_service import send_ai_interview_invite
        from tenancy.utils import get_tenant

        from .candidate_portal import create_invite

        if not _hr_only(request):
            return Response({"detail": "HR and Admin only."}, status=http_status.HTTP_403_FORBIDDEN)
        tenant = get_tenant(request=request)
        screening = CandidateScreening.objects.filter(
            pk=request.data.get("screening_id"), tenant=tenant
        ).first()
        if screening is None:
            return Response({"detail": "Screening not found."}, status=http_status.HTTP_404_NOT_FOUND)
        candidate_email = (request.data.get("candidate_email") or "").strip().lower()
        if not candidate_email:
            return Response(
                {"detail": "candidate_email is required."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )
        raw_scheduled = request.data.get("scheduled_at")
        try:
            scheduled_at = datetime.fromisoformat(str(raw_scheduled).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return Response(
                {"detail": "scheduled_at must be an ISO date-time."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )
        if timezone.is_naive(scheduled_at):
            scheduled_at = timezone.make_aware(scheduled_at)
        if scheduled_at <= timezone.now():
            return Response(
                {"detail": "scheduled_at must be in the future."},
                status=http_status.HTTP_400_BAD_REQUEST,
            )
        invite = create_invite(screening, candidate_email, scheduled_at, request.user, tenant)
        link = request.build_absolute_uri(f"/ai-interview/{invite.token}")
        send_ai_interview_invite(
            tenant,
            candidate_email,
            invite.candidate_name,
            link,
            invite.scheduled_at,
            invite.expires_at,
        )
        log_action(
            request,
            action="AI_TOOL_CALL",
            model_name="CandidateInterviewInvite",
            object_id=invite.pk,
            description=f"AI interview link sent to {candidate_email}",
            user=request.user,
            tenant=tenant,
            audit_status=AuditLog.Status.ACTION_EXECUTED,
            tool_name="ai_interview_link",
            metadata={"source": "recruiting", "scheduled_at": invite.scheduled_at.isoformat()},
        )
        return Response(
            {
                "id": invite.pk,
                "link": link,
                "candidate_email": candidate_email,
                "scheduled_at": invite.scheduled_at.isoformat(),
                "expires_at": invite.expires_at.isoformat(),
                "window_minutes": 30,
            },
            status=http_status.HTTP_201_CREATED,
        )


def _candidate_invite(token):
    from .models import CandidateInterviewInvite

    return CandidateInterviewInvite.objects.filter(token=token).first()


class CandidateInterviewInfoView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, token):
        from django.utils import timezone
        from rest_framework import status as http_status

        from .candidate_portal import info_payload

        invite = _candidate_invite(token)
        if invite is None:
            return Response({"detail": "Interview link not found."}, status=http_status.HTTP_404_NOT_FOUND)
        payload = info_payload(invite)
        payload["server_now"] = timezone.now().isoformat()
        return Response(payload)


class CandidateInterviewStartView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, token):
        from rest_framework import status as http_status

        from .candidate_portal import start_invite

        invite = _candidate_invite(token)
        if invite is None:
            return Response({"detail": "Interview link not found."}, status=http_status.HTTP_404_NOT_FOUND)
        email = (request.data.get("email") or "").strip()
        if not email:
            return Response({"detail": "Enter your email address."}, status=http_status.HTTP_400_BAD_REQUEST)
        payload, error = start_invite(invite, email)
        if error is not None:
            return _candidate_error(invite, error)
        return Response(payload)


class CandidateInterviewAnswerView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, token):
        from rest_framework import status as http_status

        from .candidate_portal import submit_answer

        invite = _candidate_invite(token)
        if invite is None:
            return Response({"detail": "Interview link not found."}, status=http_status.HTTP_404_NOT_FOUND)
        email = (request.data.get("email") or "").strip()
        payload, error = submit_answer(invite, email, request.data.get("answer"))
        if error is not None:
            return _candidate_error(invite, error)
        return Response(payload)


def _candidate_error(invite, error):
    from rest_framework import status as http_status

    from .candidate_portal import window_state

    if error == "upcoming":
        return Response(
            {
                "detail": "This interview has not started yet.",
                "state": "upcoming",
                "scheduled_at": invite.scheduled_at.isoformat(),
            },
            status=http_status.HTTP_403_FORBIDDEN,
        )
    if error == "expired":
        return Response(
            {"detail": "This interview link has expired.", "state": "expired"},
            status=http_status.HTTP_410_GONE,
        )
    if error == "email":
        return Response(
            {"detail": "This link belongs to a different email address."},
            status=http_status.HTTP_403_FORBIDDEN,
        )
    if error == "completed":
        return Response(
            {"detail": "This interview is already completed.", "state": "completed"},
            status=http_status.HTTP_410_GONE,
        )
    if error == "not_started":
        return Response(
            {"detail": "Start the interview before answering.", "state": window_state(invite)},
            status=http_status.HTTP_409_CONFLICT,
        )
    if error == "empty":
        return Response(
            {"detail": "Write an answer before submitting."},
            status=http_status.HTTP_400_BAD_REQUEST,
        )
    return Response({"detail": "The interview could not continue."}, status=http_status.HTTP_400_BAD_REQUEST)


class GoogleCalendarStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .google_calendar import is_configured
        from .models import GoogleCalendarCredential

        credential = GoogleCalendarCredential.objects.filter(user = request.user).first()
        return Response(
            {
                "configured": is_configured(),
                "connected": credential is not None,
                "connected_email": credential.connected_email if credential else "",
                "calendar_id": credential.calendar_id if credential else "",
            }
        )


class GoogleCalendarConnectView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.core import signing

        from .google_calendar import build_auth_url, is_configured

        if not is_configured():
            return Response(
                {"detail": "Google Calendar OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET."},
                status = 503,
            )
        state = signing.dumps(
            {"user_id": request.user.pk, "tenant_id": request.user.tenant_id}
        )
        return Response({"auth_url": build_auth_url(request, state)})


class GoogleCalendarCallbackView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        import logging

        from datetime import timedelta

        from django.contrib.auth import get_user_model
        from django.core import signing
        from django.shortcuts import redirect
        from django.utils import timezone

        from .google_calendar import exchange_code, fetch_email, frontend_base, is_configured
        from .models import GoogleCalendarCredential

        logger = logging.getLogger(__name__)
        try:
            state = signing.loads(request.query_params.get("state") or "", max_age = 600)
        except signing.BadSignature:
            return Response({"detail": "Invalid OAuth state."}, status = 400)
        if not is_configured():
            return Response(
                {"detail": "Google Calendar OAuth is not configured."}, status = 503
            )
        code = request.query_params.get("code")
        if not code:
            return Response({"detail": "Missing authorization code."}, status = 400)
        try:
            tokens = exchange_code(request, code)
        except Exception:
            logger.exception("Google token exchange failed")
            return Response({"detail": "Google token exchange failed."}, status = 502)
        user = get_user_model().objects.filter(pk = state.get("user_id")).first()
        if user is None:
            return Response({"detail": "Unknown user."}, status = 400)
        existing = GoogleCalendarCredential.objects.filter(user = user).first()
        refresh_token = tokens.get("refresh_token") or (
            existing.refresh_token if existing else ""
        )
        GoogleCalendarCredential.objects.update_or_create(
            user = user,
            defaults = {
                "tenant_id": state.get("tenant_id") or user.tenant_id,
                "connected_email": fetch_email(tokens.get("access_token", "")),
                "access_token": tokens.get("access_token", ""),
                "refresh_token": refresh_token,
                "token_expiry": timezone.now()
                + timedelta(seconds = int(tokens.get("expires_in", 3600))),
            },
        )
        return redirect(f"{frontend_base()}/meetings?google=connected")


class GoogleCalendarDisconnectView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        import logging

        from .google_calendar import revoke
        from .models import GoogleCalendarCredential

        credential = GoogleCalendarCredential.objects.filter(user = request.user).first()
        if credential is not None:
            try:
                revoke(credential)
            except Exception:
                logging.getLogger(__name__).exception("Google revoke failed")
            credential.delete()
        return Response({"detail": "Google Calendar disconnected."})


class PublicBookingInfoView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LocalAnonRateThrottle]

    def get(self, request, slug):
        from django.utils import timezone

        from tenancy.models import Organization

        from .models import InterviewSlot

        tenant = Organization.objects.filter(slug = slug).first()
        if tenant is None:
            return Response({"detail": "Booking page not found."}, status = 404)
        slots = InterviewSlot.objects.filter(
            tenant = tenant,
            status = InterviewSlot.Status.OPEN,
            starts_at__gt = timezone.now(),
        )[:60]
        return Response(
            {
                "tenant": {
                    "name": tenant.name,
                    "slug": tenant.slug,
                    "accent_color": tenant.accent_color,
                    "business_unit": tenant.business_unit,
                },
                "slots": [
                    {
                        "id": slot.pk,
                        "interviewer_name": slot.interviewer_name,
                        "starts_at": slot.starts_at.isoformat(),
                        "ends_at": slot.ends_at.isoformat(),
                    }
                    for slot in slots
                ],
            }
        )


class PublicBookSlotView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LocalAnonRateThrottle]

    def post(self, request, slug):
        from tenancy.models import Organization

        from .interviews import book_slot_atomic

        tenant = Organization.objects.filter(slug = slug).first()
        if tenant is None:
            return Response({"detail": "Booking page not found."}, status = 404)
        name = (request.data.get("name") or "").strip()
        email = (request.data.get("email") or "").strip()
        if not name or not email:
            return Response(
                {"detail": "Name and email are required."}, status = 400
            )
        booking, error = book_slot_atomic(
            request.data.get("slot_id"), None, name, email, None, tenant
        )
        if booking is None:
            return Response({"detail": error}, status = 409)
        return Response(
            {
                "id": booking.pk,
                "candidate_name": booking.candidate_name,
                "candidate_email": booking.candidate_email,
                "starts_at": booking.slot.starts_at.isoformat(),
                "ends_at": booking.slot.ends_at.isoformat(),
                "meeting_link": booking.meeting_link,
                "interviewer_name": booking.slot.interviewer_name,
            },
            status = 201,
        )


class OnboardingQuizView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from rest_framework import status as http_status

        from employees.models import OnboardingPlan
        from tenancy.utils import get_tenant

        from .interviews import grade_quiz

        plan = OnboardingPlan.objects.filter(
            pk=request.data.get("plan_id"), tenant=get_tenant(request=request)
        ).first()
        if plan is None:
            return Response({"detail": "Onboarding plan not found."}, status=http_status.HTTP_404_NOT_FOUND)
        answers = request.data.get("answers") or []
        score = grade_quiz(plan.quiz or [], answers)
        plan.quiz_score = score
        plan.save(update_fields=["quiz_score"])
        results = [
            {
                "correct": (answers[i] == q.get("answer_index")) if i < len(answers) else False,
                "correct_index": q.get("answer_index"),
            }
            for i, q in enumerate(plan.quiz or [])
        ]
        return Response(
            {
                "plan_id": plan.pk,
                "quiz_score": score,
                "quiz_total": plan.quiz_total,
                "results": results,
            }
        )
