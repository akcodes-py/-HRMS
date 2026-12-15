import logging
import sys
import threading

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone

logger = logging.getLogger(__name__)

TENANT_ACCENTS = {
    "snapdeal": "#f43f5e",
    "unicommerce": "#0ea5e9",
    "stellaro": "#f59e0b",
}
DEFAULT_ACCENT = "#6366f1"


def _is_test_mode():
    if getattr(settings, "TESTING", False):
        return True
    return "test" in sys.argv or "pytest" in sys.argv[0]


def _accent_for(tenant):
    slug = getattr(tenant, "slug", "") or ""
    return TENANT_ACCENTS.get(slug, DEFAULT_ACCENT)


def _tenant_name(tenant):
    return getattr(tenant, "name", "") or "PeopleOS"


def render_email(tenant, heading, body_html, cta_text = "", cta_url = ""):
    accent = _accent_for(tenant)
    name = _tenant_name(tenant)
    cta_block = ""
    if cta_text and cta_url:
        cta_block = (
            f'<p style="margin:24px 0"><a href="{cta_url}" '
            f'style="background:{accent};color:#ffffff;padding:12px 22px;'
            f'border-radius:10px;text-decoration:none;font-weight:600">{cta_text}</a></p>'
        )
    return (
        f'<div style="font-family:Inter,Segoe UI,Arial,sans-serif;max-width:560px;'
        f'margin:0 auto;padding:32px 24px;color:#0f172a">'
        f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:24px">'
        f'<span style="display:inline-block;width:36px;height:36px;border-radius:10px;'
        f'background:{accent};color:#fff;font-weight:800;text-align:center;'
        f'line-height:36px">P</span>'
        f'<span style="font-size:18px;font-weight:700">{name}</span>'
        f'<span style="font-size:12px;color:#64748b">via PeopleOS</span></div>'
        f'<h1 style="font-size:22px;margin:0 0 12px">{heading}</h1>'
        f'<div style="font-size:15px;line-height:1.6;color:#334155">{body_html}</div>'
        f"{cta_block}"
        f'<p style="margin-top:32px;font-size:12px;color:#94a3b8">'
        f"Sent by {name} PeopleOS. If you did not expect this email, you can ignore it.</p>"
        f"</div>"
    )


def _deliver(tenant, recipient_email, subject, event_type, html_body, text_body):
    from integrations.models import EmailLog

    backend_name = getattr(settings, "EMAIL_BACKEND", "") or ""
    is_console = "console" in backend_name or "locmem" in backend_name
    status_value = EmailLog.Status.CONSOLE if is_console else EmailLog.Status.SENT
    error_message = ""
    try:
        message = EmailMultiAlternatives(
            subject = subject,
            body = text_body,
            from_email = getattr(settings, "DEFAULT_FROM_EMAIL", None),
            to = [recipient_email],
        )
        message.attach_alternative(html_body, "text/html")
        message.send(fail_silently = False)
    except Exception as exc:
        status_value = EmailLog.Status.FAILED
        error_message = str(exc)[:500]
        logger.warning("Platform email failed (%s -> %s): %s", event_type, recipient_email, exc)
    try:
        return EmailLog.objects.create(
            tenant = tenant,
            recipient_email = recipient_email,
            subject = subject,
            event_type = event_type,
            status = status_value,
            error_message = error_message,
        )
    except Exception:
        logger.exception("Failed to write EmailLog for %s", event_type)
        return None


def send_platform_email(tenant, recipient_email, subject, event_type, html_body, text_body):
    if not recipient_email:
        return None
    if _is_test_mode():
        return _deliver(tenant, recipient_email, subject, event_type, html_body, text_body)
    thread = threading.Thread(
        target = _deliver,
        args = (tenant, recipient_email, subject, event_type, html_body, text_body),
        daemon = True,
    )
    thread.start()
    return None


def _send_simple(tenant, recipient_email, subject, event_type, heading, body_html, body_text, cta_text = "", cta_url = ""):
    html_body = render_email(tenant, heading, body_html, cta_text, cta_url)
    return send_platform_email(tenant, recipient_email, subject, event_type, html_body, body_text)


def send_otp_email(tenant, email, otp):
    return _send_simple(
        tenant,
        email,
        "PeopleOS password reset code",
        "auth.otp_requested",
        "Your password reset code",
        f"<p>Your <strong>PeopleOS</strong> password reset code is "
        f'<strong style="font-size:22px;letter-spacing:4px">{otp}</strong>.</p>'
        "<p>It expires in 10 minutes. If you did not request this, ignore this email.</p>",
        f"Your PeopleOS password reset code is {otp}. It expires in 10 minutes.",
    )


def send_password_reset_confirmation(tenant, email):
    return _send_simple(
        tenant,
        email,
        "Your PeopleOS password was reset",
        "auth.password_reset",
        "Password updated",
        "<p>Your password was successfully reset. If this was not you, contact your HR admin immediately.</p>",
        "Your PeopleOS password was successfully reset.",
    )


def send_candidate_shortlisted(tenant, recipient_email, candidate_name, fit_score):
    return _send_simple(
        tenant,
        recipient_email,
        f"Candidate shortlisted: {candidate_name}",
        "candidate.shortlisted",
        "Candidate shortlisted",
        f"<p><strong>{candidate_name}</strong> scored <strong>{fit_score}</strong> on the resume screen "
        "and is ready for the AI voice screen.</p>",
        f"Candidate {candidate_name} shortlisted with fit score {fit_score}.",
    )


def send_stage1_invite(tenant, recipient_email, candidate_name):
    return _send_simple(
        tenant,
        recipient_email,
        f"AI voice screen invite: {candidate_name}",
        "candidate.stage1_invite",
        "Stage 1 — AI voice screen",
        f"<p>Hi {candidate_name}, you have been invited to complete a short AI voice screening "
        "for your application. Please keep your answers concise and specific.</p>",
        f"Hi {candidate_name}, you are invited to complete the AI voice screen.",
    )


def send_stage2_invite(tenant, recipient_email, candidate_name):
    return _send_simple(
        tenant,
        recipient_email,
        f"Technical round invite: {candidate_name}",
        "candidate.stage2_invite",
        "Stage 2 — Technical + video round",
        f"<p>Hi {candidate_name}, you have advanced to the technical round. "
        "You will complete a timed coding task and record a short video explanation.</p>",
        f"Hi {candidate_name}, you are invited to the technical and video round.",
    )


def send_ai_interview_invite(tenant, recipient_email, candidate_name, link, scheduled_at, expires_at):
    start_label = timezone.localtime(scheduled_at).strftime("%d %b %Y, %I:%M %p")
    close_label = timezone.localtime(expires_at).strftime("%I:%M %p")
    return _send_simple(
        tenant,
        recipient_email,
        f"Your AI interview with {_tenant_name(tenant)}",
        "candidate.ai_interview_invited",
        "Your AI interview is scheduled",
        f"<p>Hi <strong>{candidate_name or 'there'}</strong>,</p>"
        f"<p>Your AI screening interview opens at <strong>{start_label}</strong> and closes at "
        f"<strong>{close_label}</strong> (30 minutes only).</p>"
        f"<p>The link works only for this email address: <strong>{recipient_email}</strong>.</p>",
        f"AI interview with {_tenant_name(tenant)}: {link}. Starts {start_label}, closes {close_label}. "
        f"Enter with {recipient_email}.",
        cta_text="Open AI interview",
        cta_url=link,
    )


def send_slot_confirmation(tenant, recipient_email, candidate_name, starts_at, meeting_link, role_label = "Candidate"):
    return _send_simple(
        tenant,
        recipient_email,
        f"Interview scheduled: {candidate_name}",
        "interview.scheduled",
        "Interview scheduled",
        f"<p>Your interview with <strong>{candidate_name}</strong> ({role_label}) is confirmed.</p>"
        f"<p><strong>When:</strong> {starts_at}<br><strong>Meeting:</strong> "
        f'<a href="{meeting_link}">{meeting_link}</a></p>',
        f"Interview with {candidate_name} scheduled at {starts_at}. Meeting: {meeting_link}",
    )


def send_offer_letter(tenant, recipient_email, candidate_name):
    return _send_simple(
        tenant,
        recipient_email,
        f"Offer letter: {candidate_name}",
        "offer.sent",
        "Offer letter",
        f"<p>Dear {candidate_name},</p>"
        "<p>We are delighted to offer you the role based on your interview performance. "
        "Our HR team will share the detailed compensation letter and onboarding schedule shortly.</p>"
        "<p>Welcome aboard.</p>",
        f"Dear {candidate_name}, we are delighted to offer you the role.",
    )


def send_onboarding_welcome(tenant, recipient_email, candidate_name, checklist_labels):
    items = "".join(f"<li>{label}</li>" for label in checklist_labels[:7])
    return _send_simple(
        tenant,
        recipient_email,
        f"Welcome to {_tenant_name(tenant)}: {candidate_name}",
        "employee.hired",
        "Welcome aboard — your 30-day onboarding plan",
        f"<p>Hi {candidate_name}, your onboarding plan is ready. Here is your first week:</p>"
        f"<ul>{items}</ul>"
        "<p>Please also complete the Day-1 policy micro-quiz in PeopleOS.</p>",
        f"Welcome {candidate_name}. Your 30-day onboarding plan is ready in PeopleOS.",
    )


def send_leave_receipt(tenant, recipient_email, leave_type, start_date, end_date, days):
    return _send_simple(
        tenant,
        recipient_email,
        "Leave request received",
        "leave.requested",
        "Leave request received",
        f"<p>Your <strong>{leave_type}</strong> leave request for "
        f"<strong>{start_date} to {end_date}</strong> ({days} day(s)) has been submitted "
        "and is pending approval.</p>",
        f"Leave request received: {leave_type} {start_date} to {end_date} ({days} days).",
    )


def send_security_alert(tenant, recipient_email, event_type, detail):
    return _send_simple(
        tenant,
        recipient_email,
        f"Security alert: {event_type}",
        "security.blocked",
        "Security alert",
        f"<p>A security event was blocked in {_tenant_name(tenant)}:</p>"
        f"<p><strong>{event_type}</strong> — {detail}</p>"
        "<p>Review the Audit Trail in PeopleOS for full context.</p>",
        f"Security alert {event_type}: {detail}",
    )


def notify_tenant_hr_admins(tenant, event_type, detail):
    from django.contrib.auth import get_user_model

    User = get_user_model()
    admins = User.objects.filter(tenant = tenant, role__in = ["HR", "ADMIN"], is_active = True)
    for admin in admins:
        send_security_alert(tenant, admin.email, event_type, detail)
