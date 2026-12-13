from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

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
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        text = serializer.validated_data["message"]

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
            # A failed first turn should not leave an empty thread behind.
            if requested_id is None and not conversation.messages.exists():
                conversation.delete()
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

        conversation.refresh_from_db()
        return Response(
            {
                "conversation": ConversationSerializer(conversation).data,
                "reply": MessageSerializer(reply).data,
            },
            status=status.HTTP_201_CREATED,
        )


class StatusView(APIView):
    """Tell the UI whether Natt AI is usable and what it can do for this role."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.conf import settings

        tools = tools_for(request.user)
        return Response(
            {
                "configured": is_configured(),
                "model": settings.NATT_AI["MODEL"],
                "retention_days": settings.NATT_AI["RETENTION_DAYS"],
                "tools": [
                    {"name": tool.name, "description": tool.description} for tool in tools
                ],
            }
        )
