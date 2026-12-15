from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from audits.utils import mark_audit_logged

from .models import Conversation
from .serializers import (
    ChatRequestSerializer,
    ConversationSerializer,
    MessageSerializer,
)
from .services import agent
from .services.groq_client import AgentError, AgentNotConfigured, is_configured
from .services.retention import prune_expired
from .services.tools import tools_for
from .throttles import NattAIThrottle


class ConversationViewSet(viewsets.ModelViewSet):
    """CRUD for the signed-in user's private Natt AI threads."""

    serializer_class = ConversationSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        return (
            Conversation.objects.filter(user=self.request.user)
            .annotate(message_count=Count("messages"))
            .order_by("-last_activity")
        )

    def list(self, request, *args, **kwargs):
        prune_expired(request.user)
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def create(self, request, *args, **kwargs):
        prune_expired(request.user)
        return super().create(request, *args, **kwargs)

    @action(detail=True, methods=["get"])
    def messages(self, request, pk=None):
        conversation = self.get_object()
        conversation.touch()
        payload = MessageSerializer(conversation.messages.all(), many=True).data
        return Response({"conversation": ConversationSerializer(conversation).data, "results": payload})


class ChatView(APIView):
    """One Natt AI turn: send a message, get the agent's reply."""

    permission_classes = [IsAuthenticated]
    serializer_class = ChatRequestSerializer
    throttle_classes = [NattAIThrottle]

    def post(self, request):
        from core.quotas import quota_add_tokens, quota_gate

        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        text = serializer.validated_data["message"]
        tenant = getattr(request.user, "tenant", None)
        retry_after = quota_gate(tenant)
        if retry_after is not None:
            response = Response(
                {"detail": "Daily AI quota exceeded for your workspace."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
            response["Retry-After"] = str(retry_after)
            return response

        if not is_configured():
            return Response(
                {
                    "detail": "Natt AI is not configured yet. "
                    "Add OPENROUTER_API_KEY to backend/.env and restart the API."
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        prune_expired(request.user)
        requested_id = serializer.validated_data.get("conversation_id")
        try:
            conversation = agent.ensure_conversation(request.user, requested_id)
        except Conversation.DoesNotExist:
            return Response(
                {"detail": "That conversation does not exist."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            reply = agent.run_turn(request.user, conversation, text)
        except AgentNotConfigured as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except AgentError as exc:
            if requested_id is None and not conversation.messages.exists():
                conversation.delete()
            import logging

            from policies.services import hybrid_search

            logger = logging.getLogger(__name__)
            citations = []
            try:
                chunks, _top, _dense, _keyword = hybrid_search(
                    text,
                    getattr(request.user, "tenant", None),
                    request.user.role,
                    limit = 3,
                )
                citations = [
                    {
                        "document": chunk["document"],
                        "section": chunk["section"],
                        "excerpt": chunk["content"],
                    }
                    for chunk in chunks
                ]
            except Exception:
                logger.exception("Degraded policy fallback failed")
            mark_audit_logged(request)
            return Response(
                {
                    "degraded_mode": True,
                    "detail": str(exc),
                    "citations": citations,
                },
                status=status.HTTP_200_OK,
            )

        conversation.refresh_from_db()
        quota_add_tokens(tenant, getattr(reply, "token_count", 0) or 0)
        mark_audit_logged(request)
        return Response(
            {
                "conversation": ConversationSerializer(conversation).data,
                "reply": MessageSerializer(reply).data,
            },
            status=status.HTTP_201_CREATED,
        )


class PendingActionView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_pending(self, request, pk):
        from .models import PendingAction

        return PendingAction.objects.filter(pk=pk, user=request.user).first()

    def post(self, request, pk, action):
        from core.idempotency import idempotent_response

        return idempotent_response(
            request, "confirm-action", lambda: self._handle(request, pk, action)
        )

    def _handle(self, request, pk, action):
        from django.utils import timezone
        from rest_framework.exceptions import ValidationError

        from attendence.models import LeaveRequest
        from attendence.serializers import LeaveRequestSerializer
        from audits.models import AuditLog
        from audits.utils import log_action
        from integrations.emitter import emit_webhook_event

        pending = self._get_pending(request, pk)
        if pending is None:
            return Response({"detail": "Pending action not found."}, status=status.HTTP_404_NOT_FOUND)
        if pending.status != pending.Status.PENDING_CONFIRMATION:
            return Response(
                {"detail": f"This action is already {pending.status.lower().replace('_', ' ')}."},
                status=status.HTTP_409_CONFLICT,
            )
        if action == "cancel":
            pending.status = pending.Status.CANCELLED
            pending.decided_at = timezone.now()
            pending.save(update_fields=["status", "decided_at"])
            log_action(
                request,
                action="AI_TOOL_CALL",
                model_name="PendingAction",
                object_id=pending.pk,
                description=f"User cancelled pending action {pending.action_type}",
                user=request.user,
                tenant=getattr(request.user, "tenant", None),
                audit_status=AuditLog.Status.BLOCKED,
                tool_name=pending.action_type,
                reason="cancelled_by_user",
                metadata={"source": "natt_ai_hitl"},
            )
            return Response({"id": pending.pk, "status": pending.status})
        if pending.action_type != "draft_leave_request":
            return Response({"detail": "Unsupported pending action."}, status=status.HTTP_400_BAD_REQUEST)
        payload = pending.payload or {}
        employee = getattr(request.user, "employee", None)
        if employee is None:
            return Response(
                {"detail": "This account has no employee profile."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = LeaveRequestSerializer(
            data={
                "leave_type": payload.get("leave_type"),
                "start_date": payload.get("start_date"),
                "end_date": payload.get("end_date"),
                "reason": payload.get("reason"),
            },
            context={"request": request},
        )
        try:
            serializer.is_valid(raise_exception=True)
        except ValidationError as exc:
            return Response({"detail": str(exc.detail)}, status=status.HTTP_400_BAD_REQUEST)
        leave = serializer.save(employee=employee, tenant=getattr(request.user, "tenant", None))
        pending.status = pending.Status.EXECUTED
        pending.decided_at = timezone.now()
        pending.result = {"leave_id": leave.pk, "status": leave.status}
        pending.save(update_fields=["status", "decided_at", "result"])
        log_action(
            request,
            action="ACTION_CONFIRMED",
            model_name="PendingAction",
            object_id=pending.pk,
            description=f"HITL leave request executed for {employee.employee_id}",
            user=request.user,
            tenant=getattr(request.user, "tenant", None),
            audit_status=AuditLog.Status.ACTION_EXECUTED,
            tool_name=pending.action_type,
            metadata={"source": "natt_ai_hitl", "leave_id": leave.pk},
        )
        emit_webhook_event(
            "leave.requested",
            {
                "leave_id": leave.pk,
                "employee_id": employee.employee_id,
                "leave_type": leave.leave_type,
                "start_date": str(leave.start_date),
                "end_date": str(leave.end_date),
                "days": leave.days,
            },
            tenant=getattr(request.user, "tenant", None),
        )
        from services.email_service import send_leave_receipt

        send_leave_receipt(
            getattr(request.user, "tenant", None),
            request.user.email,
            leave.get_leave_type_display(),
            leave.start_date.strftime("%d %b %Y"),
            leave.end_date.strftime("%d %b %Y"),
            leave.days,
        )
        return Response(
            {
                "id": pending.pk,
                "status": pending.status,
                "leave_id": leave.pk,
                "leave_status": leave.status,
            }
        )


class StatusView(APIView):
    """Tell the UI whether Natt AI is usable and what it can do for this role."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.conf import settings

        tools = tools_for(request.user)
        tenant = getattr(request.user, "tenant", None)
        return Response(
            {
                "tenant": tenant.slug if tenant else "",
                "tenant_name": tenant.name if tenant else "",
                "role": request.user.role,
                "configured": is_configured(),
                "model": settings.NATT_AI["MODEL"],
                "retention_days": settings.NATT_AI["RETENTION_DAYS"],
                "tools": [
                    {"name": tool.name, "description": tool.description} for tool in tools
                ],
            }
        )
