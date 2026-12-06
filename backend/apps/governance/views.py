from datetime import timedelta

from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.accounts.permissions import IsAdminOrReadOnly, OrganizationQuerysetMixin, has_role
from .models import AccessRequest, DataClassification, DatasetClassification, DatasetPermission, RetentionPolicy
from .serializers import (
    AccessRequestSerializer,
    DataClassificationSerializer,
    DatasetClassificationSerializer,
    DatasetPermissionSerializer,
    RetentionPolicySerializer,
)
from .services import enforce_retention


class DataClassificationViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = DataClassificationSerializer
    queryset = DataClassification.objects.all()
    permission_classes = [IsAdminOrReadOnly]
    search_fields = ["name", "description"]


class DatasetClassificationViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = DatasetClassificationSerializer
    queryset = DatasetClassification.objects.select_related("dataset", "classification", "assigned_by").all()
    organization_field = "dataset__organization"
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["classification", "dataset"]


class AccessRequestViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = AccessRequestSerializer
    queryset = AccessRequest.objects.select_related("dataset", "requested_by", "reviewed_by").all()
    filterset_fields = ["status", "dataset", "requested_access"]
    search_fields = ["justification", "dataset__name"]

    reviewer_roles = (Role.SUPER_ADMIN, Role.GOVERNANCE_MANAGER, Role.DATA_OWNER)

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if user.is_super_admin or has_role(user, *self.reviewer_roles):
            return queryset
        return queryset.filter(requested_by=user)

    def _ensure_reviewer(self, request):
        if not has_role(request.user, *self.reviewer_roles):
            raise PermissionDenied("You do not have permission to review access requests.")

    def perform_update(self, serializer):
        access_request = self.get_object()
        if access_request.requested_by_id != self.request.user.id and not self.request.user.is_super_admin:
            raise PermissionDenied("Only the requester can edit an access request.")
        if access_request.status != AccessRequest.STATUS_PENDING:
            raise PermissionDenied("Decided access requests cannot be edited.")
        serializer.save()

    def perform_destroy(self, instance):
        if instance.requested_by_id != self.request.user.id and not self.request.user.is_super_admin:
            raise PermissionDenied("Only the requester can withdraw an access request.")
        if instance.status != AccessRequest.STATUS_PENDING:
            raise PermissionDenied("Decided access requests cannot be deleted.")
        instance.delete()

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        self._ensure_reviewer(request)
        access_request = self.get_object()
        if access_request.status != AccessRequest.STATUS_PENDING:
            return Response({"detail": "Request already decided."}, status=status.HTTP_400_BAD_REQUEST)
        access_request.status = AccessRequest.STATUS_APPROVED
        access_request.reviewed_by = request.user
        access_request.review_comment = request.data.get("comment", "")
        access_request.decided_at = timezone.now()
        expires_at = access_request.expires_at or (timezone.now() + timedelta(days=30))
        access_request.expires_at = expires_at
        access_request.save()
        DatasetPermission.objects.update_or_create(
            dataset=access_request.dataset,
            user=access_request.requested_by,
            defaults={
                "can_read": True,
                "can_write": access_request.requested_access == "WRITE",
                "granted_by": request.user,
                "expires_at": expires_at,
            },
        )
        return Response(AccessRequestSerializer(access_request).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        self._ensure_reviewer(request)
        access_request = self.get_object()
        if access_request.status != AccessRequest.STATUS_PENDING:
            return Response({"detail": "Request already decided."}, status=status.HTTP_400_BAD_REQUEST)
        access_request.status = AccessRequest.STATUS_REJECTED
        access_request.reviewed_by = request.user
        access_request.review_comment = request.data.get("comment", "")
        access_request.decided_at = timezone.now()
        access_request.save()
        return Response(AccessRequestSerializer(access_request).data)


class DatasetPermissionViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = DatasetPermissionSerializer
    queryset = DatasetPermission.objects.select_related("dataset", "user", "role", "granted_by").all()
    organization_field = "dataset__organization"
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["dataset", "user", "role", "can_read", "can_write"]


class RetentionPolicyViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = RetentionPolicySerializer
    queryset = RetentionPolicy.objects.select_related("dataset", "created_by").all()
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["is_active", "action", "dataset"]

    @action(detail=True, methods=["post"])
    def enforce(self, request, pk=None):
        policy = self.get_object()
        dry_run = request.data.get("dry_run", True)
        try:
            result = enforce_retention(policy, dry_run=bool(dry_run))
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(result)
