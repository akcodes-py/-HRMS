import logging

from datetime import timedelta
from urllib.parse import quote, urlencode

import httpx

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
USERINFO_ENDPOINT = "https://www.googleapis.com/oauth2/v3/userinfo"
CALENDAR_ENDPOINT = "https://www.googleapis.com/calendar/v3"
SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "openid",
    "email",
]
TIMEOUT = httpx.Timeout(15.0, connect=5.0)


def oauth_config():
    return getattr(settings, "GOOGLE_OAUTH", {}) or {}


def is_configured():
    config = oauth_config()
    return bool(config.get("CLIENT_ID") and config.get("CLIENT_SECRET"))


def redirect_uri(request):
    configured = oauth_config().get("REDIRECT_URI")
    if configured:
        return configured
    return request.build_absolute_uri("/api/meetings/google/callback/")


def frontend_base():
    return (getattr(settings, "FRONTEND_BASE_URL", "") or "").rstrip("/")


def build_auth_url(request, state):
    params = {
        "client_id": oauth_config()["CLIENT_ID"],
        "redirect_uri": redirect_uri(request),
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{AUTH_ENDPOINT}?{urlencode(params)}"


def exchange_code(request, code):
    response = httpx.post(
        TOKEN_ENDPOINT,
        data={
            "code": code,
            "client_id": oauth_config()["CLIENT_ID"],
            "client_secret": oauth_config()["CLIENT_SECRET"],
            "redirect_uri": redirect_uri(request),
            "grant_type": "authorization_code",
        },
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def fetch_email(access_token):
    response = httpx.get(
        USERINFO_ENDPOINT,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=TIMEOUT,
    )
    if response.status_code >= 400:
        return ""
    return response.json().get("email", "")


def access_token_for(credential):
    if credential.token_expiry and credential.token_expiry > timezone.now() + timedelta(minutes=2):
        return credential.access_token
    if not credential.refresh_token:
        return credential.access_token
    response = httpx.post(
        TOKEN_ENDPOINT,
        data={
            "refresh_token": credential.refresh_token,
            "client_id": oauth_config()["CLIENT_ID"],
            "client_secret": oauth_config()["CLIENT_SECRET"],
            "grant_type": "refresh_token",
        },
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    tokens = response.json()
    credential.access_token = tokens.get("access_token", credential.access_token)
    credential.token_expiry = timezone.now() + timedelta(seconds=int(tokens.get("expires_in", 3600)))
    credential.save(update_fields=["access_token", "token_expiry", "updated_at"])
    return credential.access_token


def create_calendar_event(credential, booking):
    token = access_token_for(credential)
    slot = booking.slot
    attendees = []
    if booking.candidate_email:
        attendees.append({"email": booking.candidate_email})
    payload = {
        "summary": booking.title or f"Interview: {booking.candidate_name or 'Candidate'}",
        "description": f"Scheduled via PeopleOS CredMeet. Meeting link: {booking.meeting_link}",
        "start": {"dateTime": slot.starts_at.isoformat()},
        "end": {"dateTime": slot.ends_at.isoformat()},
        "attendees": attendees,
    }
    response = httpx.post(
        f"{CALENDAR_ENDPOINT}/calendars/{quote(credential.calendar_id or 'primary', safe='')}/events",
        headers={"Authorization": f"Bearer {token}"},
        params={"sendUpdates": "all"},
        json=payload,
        timeout=TIMEOUT,
    )
    if response.status_code >= 400:
        logger.warning("Google Calendar event failed (%s): %s", response.status_code, response.text[:300])
        return "", ""
    data = response.json()
    return data.get("id", ""), data.get("htmlLink", "")


def delete_calendar_event(credential, event_id):
    if not event_id:
        return
    token = access_token_for(credential)
    response = httpx.delete(
        f"{CALENDAR_ENDPOINT}/calendars/{quote(credential.calendar_id or 'primary', safe='')}/events/{event_id}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=TIMEOUT,
    )
    if response.status_code >= 400 and response.status_code != 404:
        logger.warning("Google Calendar delete failed (%s): %s", response.status_code, response.text[:300])


def revoke(credential):
    if not credential.access_token:
        return
    httpx.post(
        REVOKE_ENDPOINT,
        data={"token": credential.access_token},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=TIMEOUT,
    )


def sync_booking(booking_id):
    from .models import GoogleCalendarCredential, ScheduledInterview

    booking = (
        ScheduledInterview.objects.filter(pk=booking_id)
        .select_related("slot", "booked_by")
        .first()
    )
    if booking is None or booking.booked_by is None:
        return
    credential = GoogleCalendarCredential.objects.filter(user=booking.booked_by).first()
    if credential is None:
        return
    try:
        event_id, event_link = create_calendar_event(credential, booking)
        if event_id:
            ScheduledInterview.objects.filter(pk=booking_id).update(
                google_event_id=event_id, google_event_link=event_link
            )
    except Exception:
        logger.exception("Google Calendar sync failed for booking %s", booking_id)


def remove_booking_event(user_id, event_id):
    from .models import GoogleCalendarCredential

    if not event_id:
        return
    credential = GoogleCalendarCredential.objects.filter(user_id=user_id).first()
    if credential is None:
        return
    try:
        delete_calendar_event(credential, event_id)
    except Exception:
        logger.exception("Google Calendar cleanup failed for event %s", event_id)
