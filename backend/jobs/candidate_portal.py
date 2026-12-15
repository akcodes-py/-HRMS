import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from integrations.emitter import emit_webhook_event

from .interviews import build_voice_questions, score_voice_session
from .models import CandidateInterviewInvite, ScreeningSession

WINDOW_MINUTES = 30
EARLY_SEND_HOURS = 4

STATE_UPCOMING = "upcoming"
STATE_ACTIVE = "active"
STATE_EXPIRED = "expired"


def window_state(invite, now = None):
    now = now or timezone.now()
    if now < invite.scheduled_at:
        return STATE_UPCOMING
    if now >= invite.expires_at:
        return STATE_EXPIRED
    return STATE_ACTIVE


def email_matches(invite, email):
    return (invite.candidate_email or "").strip().lower() == (email or "").strip().lower()


def mask_email(email):
    local, _, domain = (email or "").partition("@")
    if not domain:
        return "***"
    return f"{local[:1]}***@{domain}"


def create_invite(screening, candidate_email, scheduled_at, user, tenant):
    CandidateInterviewInvite.objects.filter(
        screening=screening,
        candidate_email__iexact=candidate_email,
        status__in=[
            CandidateInterviewInvite.Status.SENT,
            CandidateInterviewInvite.Status.STARTED,
        ],
    ).update(status=CandidateInterviewInvite.Status.CANCELLED)
    return CandidateInterviewInvite.objects.create(
        tenant=tenant,
        screening=screening,
        candidate_name=screening.candidate_name,
        candidate_email=candidate_email,
        token=secrets.token_urlsafe(32),
        scheduled_at=scheduled_at,
        expires_at=scheduled_at + timedelta(minutes=WINDOW_MINUTES),
        created_by=user,
        sent_at=timezone.now(),
    )


def info_payload(invite):
    return {
        "candidate_name": invite.candidate_name,
        "candidate_email": mask_email(invite.candidate_email),
        "company": getattr(invite.tenant, "name", "") or "PeopleOS",
        "scheduled_at": invite.scheduled_at.isoformat(),
        "expires_at": invite.expires_at.isoformat(),
        "window_minutes": WINDOW_MINUTES,
        "state": window_state(invite),
        "status": invite.status,
        "started": bool(invite.session_id),
        "completed": invite.status == CandidateInterviewInvite.Status.COMPLETED,
    }


def question_payload(invite, session):
    questions = session.questions or []
    index = session.current_index
    remaining = max(0, int((invite.expires_at - timezone.now()).total_seconds()))
    if index >= len(questions):
        return {"done": True, "remaining_seconds": remaining}
    question = questions[index]
    return {
        "done": False,
        "index": index,
        "total": len(questions),
        "question": question.get("text", ""),
        "kind": question.get("kind", ""),
        "skill": question.get("skill", ""),
        "remaining_seconds": remaining,
    }


def start_invite(invite, email):
    with transaction.atomic():
        locked = CandidateInterviewInvite.objects.select_for_update().get(pk=invite.pk)
        state = window_state(locked)
        if state == STATE_UPCOMING:
            return None, "upcoming"
        if state == STATE_EXPIRED:
            return None, "expired"
        if not email_matches(locked, email):
            return None, "email"
        if locked.status == CandidateInterviewInvite.Status.COMPLETED:
            return None, "completed"
        session = locked.session
        if session is None:
            questions = (
                build_voice_questions(locked.screening) if locked.screening else []
            )
            session = ScreeningSession.objects.create(
                tenant=locked.tenant,
                screening=locked.screening,
                candidate_name=locked.candidate_name,
                questions=questions,
            )
            locked.session = session
            locked.started_at = timezone.now()
            locked.status = CandidateInterviewInvite.Status.STARTED
            locked.save(update_fields=["session", "started_at", "status"])
        return question_payload(locked, session), None


def submit_answer(invite, email, answer):
    with transaction.atomic():
        locked = CandidateInterviewInvite.objects.select_for_update().get(pk=invite.pk)
        state = window_state(locked)
        if state != STATE_ACTIVE:
            return None, state
        if not email_matches(locked, email):
            return None, "email"
        session = locked.session
        if session is None:
            return None, "not_started"
        if session.status != ScreeningSession.Status.IN_PROGRESS:
            return None, "completed"
        answer = (answer or "").strip()
        if not answer:
            return None, "empty"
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
        if len(answer.split()) < 8 and session.followups_used < 1 and index < len(questions):
            session.followups_used += 1
            transcript.append(
                {
                    "speaker": "interviewer",
                    "text": f"Could you expand on that with a concrete example related to {current.get('skill') or 'your experience'}?",
                }
            )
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
            locked.status = CandidateInterviewInvite.Status.COMPLETED
            locked.completed_at = timezone.now()
            locked.save(update_fields=["status", "completed_at"])
            emit_webhook_event(
                "candidate.screened",
                {
                    "session_id": session.pk,
                    "candidate_name": session.candidate_name,
                    "technical_score": session.technical_score,
                    "clarity_score": session.clarity_score,
                    "recommendation": session.recommendation,
                },
                tenant=locked.tenant,
            )
        else:
            session.save()
        payload = question_payload(locked, session)
        payload["expires_at"] = locked.expires_at.isoformat()
        return payload, None
