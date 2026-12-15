from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Organization
from .serializers import OrganizationSerializer
from .utils import get_tenant


class TenantListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        actor = getattr(request, "user", None)
        tenants = Organization.objects.all()
        if getattr(actor, "role", "") == "EMPLOYEE" and getattr(actor, "tenant", None) is not None:
            tenants = tenants.filter(pk = actor.tenant.pk)
        active = get_tenant(request = request)
        return Response(
            {
                "results": OrganizationSerializer(tenants, many = True).data,
                "active_slug": active.slug if active else "",
            }
        )
