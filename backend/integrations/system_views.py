from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from tenancy.utils import get_tenant

from .models import EmailLog


def _is_hr_admin(user):
    return user.role in ("HR", "ADMIN") or user.is_admin


class EmailLogListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_hr_admin(request.user):
            return Response(
                {"detail": "HR and Admin only."}, status=status.HTTP_403_FORBIDDEN
            )
        tenant = get_tenant(request=request)
        queryset = EmailLog.objects.filter(tenant=tenant)
        status_filter = request.query_params.get("status", "")
        if status_filter:
            queryset = queryset.filter(status=status_filter.upper())
        event_filter = request.query_params.get("event_type", "")
        if event_filter:
            queryset = queryset.filter(event_type=event_filter)
        return Response(
            [
                {
                    "id": entry.pk,
                    "recipient_email": entry.recipient_email,
                    "subject": entry.subject,
                    "event_type": entry.event_type,
                    "status": entry.status,
                    "error_message": entry.error_message,
                    "tenant": tenant.slug if tenant else "",
                    "created_at": entry.created_at.isoformat(),
                }
                for entry in queryset[:100]
            ]
        )


class TestEmailView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not _is_hr_admin(request.user):
            return Response(
                {"detail": "HR and Admin only."}, status=status.HTTP_403_FORBIDDEN
            )
        from services.email_service import send_platform_email, render_email

        tenant = get_tenant(request=request)
        tenant_name = tenant.name if tenant else "PeopleOS"
        html_body = render_email(
            tenant,
            "PeopleOS test email",
            f"<p>This is a test email from <strong>{tenant_name}</strong> PeopleOS. "
            "If you received this, SMTP delivery is working.</p>",
        )
        record = send_platform_email(
            tenant,
            request.user.email,
            f"[{tenant_name}] PeopleOS test email",
            "system.test_email",
            html_body,
            f"This is a test email from {tenant_name} PeopleOS.",
        )
        return Response(
            {
                "detail": "Test email queued.",
                "status": record.status if record is not None else "QUEUED",
                "recipient_email": request.user.email,
            },
            status=status.HTTP_202_ACCEPTED,
        )
