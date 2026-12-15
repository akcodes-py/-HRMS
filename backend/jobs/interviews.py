import re
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from audits.models import AuditLog
from audits.utils import log_action
from integrations.emitter import emit_webhook_event
from policies.services import tokenize

from .models import (
    CandidateScreening,
    InterviewSlot,
    ScheduledInterview,
    ScreeningSession,
    TechnicalVideoSession,
)

BEHAVIORAL_QUESTIONS = [
    "Tell me about a time you handled a difficult stakeholder. What did you do?",
    "Describe a situation where you had to learn something quickly. How did you approach it?",
]


def build_voice_questions(screening):
    missing = screening.missing_skills or []
    matched = screening.matched_skills or []
    questions = []
    for skill in missing[:2]:
        questions.append(
            {
                "kind": "technical_gap",
                "skill": skill,
                "text": f"Your resume does not mention {skill}. How would you approach a task requiring {skill}?",
            }
        )
    for skill in matched[:1]:
        questions.append(
            {
                "kind": "technical_strength",
                "skill": skill,
                "text": f"Walk me through a project where you used {skill} and the impact it had.",
            }
        )
    jd_tokens = [t for t in tokenize(screening.job_description or "") if len(t) > 4][:2]
    if jd_tokens:
        questions.append(
            {
                "kind": "technical_jd",
                "skill": jd_tokens[0],
                "text": f"The role needs {jd_tokens[0]}. Describe your hands-on experience with it.",
            }
        )
    for text in BEHAVIORAL_QUESTIONS:
        questions.append({"kind": "behavioral", "skill": "", "text": text})
    return questions[:5]


def score_voice_session(session):
    answers = session.answers or []
    technical_words = 0
    clarity_words = 0
    quotes = []
    for entry in answers:
        answer = entry.get("answer", "")
        words = len(answer.split())
        clarity_words += words
        if entry.get("kind", "").startswith("technical"):
            technical_words += words
        sentences = re.split(r"(?<=[.!])\s+", answer)
        for sentence in sentences:
            if len(sentence.split()) >= 6:
                quotes.append(sentence.strip()[:240])
                break
    technical_score = max(0, min(100, round(technical_words / 3)))
    clarity_score = max(0, min(100, round(clarity_words / 4)))
    combined = round((technical_score + clarity_score) / 2)
    if combined >= 60:
        recommendation = ScreeningSession.Recommendation.ADVANCE
    elif combined >= 35:
        recommendation = ScreeningSession.Recommendation.HOLD
    else:
        recommendation = ScreeningSession.Recommendation.REJECT
    return {
        "technical_score": technical_score,
        "clarity_score": clarity_score,
        "evidence_quotes": quotes[:4],
        "recommendation": recommendation,
    }


def log_integrity_flag(user, tenant, session_label, event, detail = ""):
    from services.email_service import notify_tenant_hr_admins

    notify_tenant_hr_admins(tenant, "INTEGRITY_FLAG", f"{event} {detail}".strip())
    return log_action(
        None,
        action = "OTHER",
        model_name = session_label,
        description = f"Integrity flag: {event} {detail}".strip(),
        user = user,
        tenant = tenant,
        audit_status = AuditLog.Status.BLOCKED,
        tool_name = "INTEGRITY_FLAG",
        reason = event,
        metadata = {"source": "interview_integrity", "event": event, "detail": detail[:200]},
    )


def build_task_prompt(screening):
    skills = screening.matched_skills or ["core skills"]
    focus = skills[0]
    return (
        f"Timed task ({focus}): Write a function that takes a list of employee records "
        "and returns the top 3 by attendance score, handling missing values safely. "
        "Explain your approach in the video clip."
    )


def score_technical_session(session, code_answer):
    words = len((code_answer or "").split())
    technical_score = max(0, min(100, round(words / 2)))
    communication_score = 70 if session.video_path else 40
    combined = round((technical_score + communication_score) / 2)
    if combined >= 60:
        recommendation = TechnicalVideoSession.Recommendation.HIRE_MANAGER_ROUND
    elif combined >= 35:
        recommendation = TechnicalVideoSession.Recommendation.HOLD
    else:
        recommendation = TechnicalVideoSession.Recommendation.REJECT
    return {
        "technical_score": technical_score,
        "communication_score": communication_score,
        "recommendation": recommendation,
    }


def build_calendar_payload(slot, candidate_name, candidate_email):
    meeting_link = f"https://meet.peopleos.local/interview/{uuid.uuid4()}"
    payload = {
        "summary": f"PeopleOS Interview — {candidate_name or 'Candidate'}",
        "description": "Final interview scheduled via PeopleOS (CredMeet-style slot booking).",
        "start": {"dateTime": slot.starts_at.isoformat(), "timeZone": "Asia/Kolkata"},
        "end": {"dateTime": slot.ends_at.isoformat(), "timeZone": "Asia/Kolkata"},
        "attendees": [{"email": candidate_email}] if candidate_email else [],
        "hangoutLink": meeting_link,
        "conferenceData": {"createRequest": {"requestId": str(uuid.uuid4())}},
    }
    return payload, meeting_link


def book_slot_atomic(slot_id, screening, candidate_name, candidate_email, user, tenant, title=""):
    with transaction.atomic():
        slot = (
            InterviewSlot.objects.select_for_update()
            .filter(pk = slot_id, tenant = tenant, status = InterviewSlot.Status.OPEN)
            .first()
        )
        if slot is None:
            return None, "This slot is no longer available. Please pick another time."
        claimed = InterviewSlot.objects.filter(
            pk = slot.pk, status = InterviewSlot.Status.OPEN
        ).update(status = InterviewSlot.Status.BOOKED)
        if not claimed:
            return None, "This slot is no longer available. Please pick another time."
        payload, meeting_link = build_calendar_payload(slot, candidate_name, candidate_email)
        booking = ScheduledInterview.objects.create(
            tenant = tenant,
            slot = slot,
            screening = screening,
            candidate_name = candidate_name,
            candidate_email = candidate_email,
            title = title or "Workspace meeting",
            meeting_link = meeting_link,
            calendar_payload = payload,
            booked_by = user,
        )
        from .google_calendar import sync_booking

        transaction.on_commit(lambda: sync_booking(booking.pk))
    log_action(
        None,
        action = "SLOT_BOOKED",
        model_name = "ScheduledInterview",
        object_id = booking.pk,
        description = f"Workspace meeting booked for {candidate_name or 'guest'}",
        user = user,
        tenant = tenant,
        audit_status = AuditLog.Status.ALLOWED,
        tool_name = "interview_booking",
        metadata = {"source": "credmeet_slots", "slot_id": slot.pk},
    )
    emit_webhook_event(
        "interview.scheduled",
        {
            "booking_id": booking.pk,
            "candidate_name": candidate_name,
            "starts_at": slot.starts_at.isoformat(),
            "ends_at": slot.ends_at.isoformat(),
            "meeting_link": meeting_link,
            "calendar": payload,
        },
        tenant = tenant,
    )
    from services.email_service import send_slot_confirmation

    when = slot.starts_at.strftime("%d %b %Y, %I:%M %p")
    if candidate_email:
        send_slot_confirmation(tenant, candidate_email, candidate_name, when, meeting_link, "Candidate")
    if user is not None and getattr(user, "email", ""):
        send_slot_confirmation(tenant, user.email, candidate_name, when, meeting_link, "Interviewer")
    return booking, ""


ONBOARDING_TEMPLATES = {
    "snapdeal": [
        "Day 1: HR welcome, ID card, marketplace seller onboarding walkthrough",
        "Day 2: WFH policy (Sec 2.1) acknowledgement + attendance marking setup",
        "Day 3: POSH training enrolment",
        "Week 1: Buddy assignment + first sprint shadowing",
        "Week 2: Seller lifecycle deep-dive",
        "Week 3: First independent task with mentor review",
        "Day 30: Probation check-in + leave carryover (Sec 3.2) briefing",
    ],
    "unicommerce": [
        "Day 1: HR welcome, hybrid schedule (Mon/Fri WFH) setup",
        "Day 2: Benefits enrolment — health insurance from day one",
        "Day 3: Warehouse + SaaS product tour",
        "Week 1: Buddy assignment + client onboarding shadowing",
        "Week 2: Inventory workflows deep-dive",
        "Week 3: First independent task with mentor review",
        "Day 30: Probation check-in + leave carryover briefing",
    ],
    "stellaro": [
        "Day 1: HR welcome, store/warehouse safety induction",
        "Day 2: Attendance check-in setup + grace window briefing",
        "Day 3: POSH training enrolment",
        "Week 1: Buddy assignment + store operations shadowing",
        "Week 2: Brand standards deep-dive",
        "Week 3: First independent shift with mentor review",
        "Day 30: Probation check-in + earned leave carryover briefing",
    ],
}

DEFAULT_ONBOARDING = [
    "Day 1: HR welcome and IT setup",
    "Day 2: Policy acknowledgement (WFH + leave)",
    "Day 3: Buddy assignment",
    "Week 1: Team introductions and shadowing",
    "Week 2: First independent task",
    "Week 3: Mentor review",
    "Day 30: Probation check-in",
]


def build_onboarding_checklist(tenant):
    slug = getattr(tenant, "slug", "") or ""
    items = ONBOARDING_TEMPLATES.get(slug, DEFAULT_ONBOARDING)
    return [{"label": item, "done": False} for item in items]


def build_quiz(tenant):
    from policies.models import PolicyChunk

    chunks = list(
        PolicyChunk.objects.filter(tenant = tenant)
        .filter(allowed_roles = [])
        .order_by("id")[:12]
    )
    if len(chunks) < 3:
        chunks = list(PolicyChunk.objects.filter(tenant = tenant).order_by("id")[:12])
    quiz = []
    for index, chunk in enumerate(chunks[:3]):
        sentences = [s.strip() for s in re.split(r"(?<=[.!])\s+", chunk.content) if len(s.strip()) > 30]
        if not sentences:
            continue
        correct = sentences[0]
        distractors = []
        for other in chunks:
            if other.pk == chunk.pk:
                continue
            other_sentences = [
                s.strip() for s in re.split(r"(?<=[.!])\s+", other.content) if len(s.strip()) > 30
            ]
            if other_sentences:
                distractors.append(other_sentences[0])
            if len(distractors) >= 2:
                break
        options = [correct] + distractors[:2]
        answer_index = (chunk.pk + index) % len(options) if options else 0
        ordered = []
        correct_pos = 0
        for position, option in enumerate(options):
            target = (answer_index + position) % len(options)
            while len(ordered) <= target:
                ordered.append("")
            ordered[target] = option
            if position == 0:
                correct_pos = target
        quiz.append(
            {
                "question": f"According to {chunk.section or chunk.document.title}, which statement is correct?",
                "options": ordered,
                "answer_index": correct_pos,
                "citation": f"{chunk.document.filename or chunk.document.title} · {chunk.section}",
            }
        )
    return quiz


def grade_quiz(quiz, answers):
    score = 0
    for index, question in enumerate(quiz):
        chosen = answers[index] if index < len(answers) else None
        if chosen == question.get("answer_index"):
            score += 1
    return score


def learning_tasks_for(screening):
    tasks = []
    for skill in (screening.missing_skills or [])[:3]:
        tasks.append(
            {
                "skill": skill,
                "module": f"{skill.title()} fundamentals — guided project",
                "reason": "Identified as a gap during screening",
            }
        )
    return tasks
