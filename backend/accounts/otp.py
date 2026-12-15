import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from audits.utils import log_action

from .models import PasswordResetOTP, User

OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
RESET_TOKEN_TTL_MINUTES = 15


def hash_otp(otp):
    return hashlib.sha256(otp.encode("utf-8")).hexdigest()


def _reset_token(email, otp_hash):
    secret = settings.SECRET_KEY
    raw = f"{email}:{otp_hash}:{secret}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:48]


def request_otp(email, request = None):
    email = (email or "").strip().lower()
    if not email:
        return False
    user = User.objects.filter(email = email).first()
    PasswordResetOTP.objects.filter(email = email, is_used = False).update(is_used = True)
    otp = f"{secrets.randbelow(1000000):06d}"
    record = PasswordResetOTP.objects.create(
        email = email,
        otp_hash = hash_otp(otp),
        expires_at = timezone.now() + timedelta(minutes = OTP_TTL_MINUTES),
    )
    if user is not None:
        _send_otp_email(email, otp, tenant=getattr(user, "tenant", None))
        log_action(
            request,
            action = "OTHER",
            model_name = "PasswordResetOTP",
            object_id = record.pk,
            description = "Password reset OTP requested",
            user = user,
            metadata = {"source": "forgot_password"},
        )
    return True


def _send_otp_email(email, otp, tenant = None):
    from services.email_service import send_otp_email

    send_otp_email(tenant, email, otp)


def verify_otp(email, otp, request = None):
    email = (email or "").strip().lower()
    otp = (otp or "").strip()
    record = (
        PasswordResetOTP.objects.filter(email = email, is_used = False)
        .order_by("-created_at")
        .first()
    )
    if record is None:
        return None, "No pending reset code for this email. Please request a new one."
    if timezone.now() > record.expires_at:
        record.is_used = True
        record.save(update_fields = ["is_used"])
        return None, "This code has expired. Please request a new one."
    if record.attempts >= OTP_MAX_ATTEMPTS:
        record.is_used = True
        record.save(update_fields = ["is_used"])
        return None, "Too many incorrect attempts. Please request a new code."
    if not secrets.compare_digest(hash_otp(otp), record.otp_hash):
        record.attempts += 1
        record.save(update_fields = ["attempts"])
        remaining = OTP_MAX_ATTEMPTS - record.attempts
        return None, f"Incorrect code. {remaining} attempt(s) remaining."
    token = _reset_token(email, record.otp_hash)
    return token, ""


def reset_password(email, reset_token, new_password, request = None):
    email = (email or "").strip().lower()
    record = (
        PasswordResetOTP.objects.filter(email = email, is_used = False)
        .order_by("-created_at")
        .first()
    )
    if record is None:
        return False, "No pending reset for this email."
    if timezone.now() > record.expires_at + timedelta(minutes = RESET_TOKEN_TTL_MINUTES):
        return False, "This reset session has expired. Please request a new code."
    expected = _reset_token(email, record.otp_hash)
    if not secrets.compare_digest(reset_token or "", expected):
        return False, "Invalid reset token."
    user = User.objects.filter(email = email).first()
    if user is None:
        return False, "No account found for this email."
    user.set_password(new_password)
    user.save()
    record.is_used = True
    record.save(update_fields = ["is_used"])
    log_action(
        request,
        action = "OTHER",
        model_name = "User",
        object_id = user.pk,
        description = "Password reset via email OTP",
        user = user,
        metadata = {"source": "forgot_password"},
    )
    from services.email_service import send_password_reset_confirmation

    send_password_reset_confirmation(getattr(user, "tenant", None), email)
    return True, ""
