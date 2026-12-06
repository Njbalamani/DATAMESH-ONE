from django.db.models import Q
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.organizations.models import Organization
from .models import Permission, Role, User


class UserSerializer(serializers.ModelSerializer):
    role_code = serializers.CharField(source="role.code", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    display_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "full_name", "display_name", "phone",
            "role", "role_code", "role_name", "organization", "organization_name",
            "is_active", "is_staff", "is_superuser", "must_change_password",
            "date_joined", "last_login",
        ]
        read_only_fields = ["organization", "date_joined", "last_login", "must_change_password", "is_staff", "is_superuser"]

    def validate_role(self, value):
        request = self.context.get("request")
        actor = getattr(request, "user", None)
        if value and actor and not actor.is_super_admin and value.level > (actor.role.level if actor.role else 0):
            raise serializers.ValidationError("You cannot assign a role above your own level.")
        if value and value.code == Role.SUPER_ADMIN and not (actor and actor.is_super_admin):
            raise serializers.ValidationError("Only a Super Administrator can assign the Super Administrator role.")
        return value

    def validate(self, attrs):
        request = self.context.get("request")
        actor = getattr(request, "user", None)
        if self.instance and actor and not actor.is_super_admin and self.instance.is_superuser:
            raise serializers.ValidationError("Only a Super Administrator can modify a Super Administrator account.")
        return attrs


class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    role_code = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "full_name", "phone", "role_code", "password", "is_active"]

    def validate_role_code(self, value):
        role = Role.objects.filter(code=value).first()
        if not role:
            raise serializers.ValidationError("Unknown role code.")
        actor = self.context["request"].user
        if not actor.is_super_admin:
            if role.code == Role.SUPER_ADMIN:
                raise serializers.ValidationError("Only a Super Administrator can create another Super Administrator.")
            actor_level = actor.role.level if actor.role else 0
            if role.level > actor_level:
                raise serializers.ValidationError("You cannot create a user with a role above your own level.")
        return value

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Email is already registered.")
        return value

    def create(self, validated_data):
        role_code = validated_data.pop("role_code")
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.role = Role.objects.get(code=role_code)
        user.organization = self.context["request"].user.organization
        user.set_password(password)
        user.save()
        return user


class RegisterSerializer(serializers.Serializer):
    organization_name = serializers.CharField(max_length=200)
    organization_slug = serializers.SlugField(max_length=120)
    full_name = serializers.CharField(max_length=180)
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=255)
    password = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        if User.objects.filter(Q(username=attrs["username"]) | Q(email__iexact=attrs["email"])).exists():
            raise serializers.ValidationError("Username or email is already registered.")
        if Organization.objects.filter(slug=attrs["organization_slug"]).exists():
            raise serializers.ValidationError("Organization slug is already taken.")
        return attrs

    def create(self, validated_data):
        org = Organization.objects.create(
            name=validated_data["organization_name"],
            slug=validated_data["organization_slug"],
        )
        user = User(
            username=validated_data["username"],
            email=validated_data["email"],
            full_name=validated_data["full_name"],
            organization=org,
            role=Role.objects.get(code=Role.SUPER_ADMIN),
            is_staff=True,
            is_superuser=True,
        )
        user.set_password(validated_data["password"])
        user.save()
        return user


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role_code
        token["full_name"] = user.display_name
        token["organization_id"] = user.organization_id
        return token

    def validate(self, attrs):
        identifier = attrs.get(self.username_field)
        if identifier:
            user = User.objects.filter(Q(username=identifier) | Q(email__iexact=identifier)).first()
            if user:
                attrs[self.username_field] = user.username
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "code", "name", "description", "level"]


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ["id", "code", "name", "description"]


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)
