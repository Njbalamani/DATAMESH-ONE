from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import HasRequiredRole, OrganizationQuerysetMixin
from .models import User
from .serializers import (
    ChangePasswordSerializer,
    PermissionSerializer,
    RegisterSerializer,
    RoleSerializer,
    UserCreateSerializer,
    UserSerializer,
)


class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    queryset = User.objects.select_related("organization", "role").all()
    serializer_class = UserSerializer
    search_fields = ["username", "email", "full_name"]
    ordering_fields = ["username", "date_joined", "email"]
    required_roles = (Role.SUPER_ADMIN, Role.GOVERNANCE_MANAGER, Role.DATA_OWNER)
    read_roles = (
        Role.SUPER_ADMIN,
        Role.GOVERNANCE_MANAGER,
        Role.DATA_OWNER,
        Role.DATA_ENGINEER,
        Role.DATABASE_ADMIN,
    )
    manage_roles = (Role.SUPER_ADMIN, Role.GOVERNANCE_MANAGER)
    permission_classes = [HasRequiredRole]

    def get_permissions(self):
        if self.action == "change_password":
            return [IsAuthenticated()]
        if self.action in ("create", "update", "partial_update", "destroy"):
            self.required_roles = self.manage_roles
        else:
            self.required_roles = self.read_roles
        return [permission() for permission in self.permission_classes]

    def get_serializer_class(self):
        if self.action == "create":
            return UserCreateSerializer
        return UserSerializer

    @action(detail=False, methods=["get"], url_path="roles")
    def roles(self, request):
        return Response(RoleSerializer(Role.objects.all(), many=True).data)

    @action(detail=False, methods=["get"], url_path="permissions")
    def permissions(self, request):
        from .models import Permission
        return Response(PermissionSerializer(Permission.objects.all(), many=True).data)

    @action(detail=False, methods=["post"], url_path="change-password")
    def change_password(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(serializer.validated_data["old_password"]):
            return Response({"old_password": ["Incorrect password."]}, status=status.HTTP_400_BAD_REQUEST)
        user.set_password(serializer.validated_data["new_password"])
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        return Response({"detail": "Password updated."})
