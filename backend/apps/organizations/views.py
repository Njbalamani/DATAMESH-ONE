from rest_framework import viewsets

from apps.accounts.permissions import HasRequiredRole, OrganizationQuerysetMixin
from apps.accounts.models import Role
from .models import Organization
from .serializers import OrganizationSerializer


class OrganizationViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = OrganizationSerializer
    queryset = Organization.objects.all()
    search_fields = ["name", "slug", "industry"]
    ordering_fields = ["name", "created_at"]
    required_roles = (Role.SUPER_ADMIN,)
    permission_classes = [HasRequiredRole]
