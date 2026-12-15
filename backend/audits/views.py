from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from config.permissions import IsAdminOrHR

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Read-only audit trail. HR and admins only."""

    queryset = AuditLog.objects.select_related("user", "tenant").all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdminOrHR]
    filterset_fields = ["action", "model_name", "user", "status", "tool_name", "tenant"]
    search_fields = ["description", "model_name", "object_id", "user__email"]
    ordering_fields = ["created_at", "action"]

    def get_queryset(self):
        from tenancy.utils import get_tenant

        tenant = get_tenant(request=self.request)
        queryset = super().get_queryset()
        if tenant is not None:
            from django.db.models import Q

            queryset = queryset.filter(Q(tenant=tenant) | Q(tenant__isnull=True))
        return queryset

    @action(detail=False, methods=["get"])
    def summary(self, request):
        from django.db.models import Count

        by_action = list(
            AuditLog.objects.values("action").annotate(count=Count("id")).order_by("-count")
        )
        return Response(
            {
                "total": self.get_queryset().count(),
                "by_action": by_action,
                "recent": AuditLogSerializer(
                    self.get_queryset()[:10], many=True
                ).data,
            }
        )
