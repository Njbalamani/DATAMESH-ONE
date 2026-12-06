import json
import logging
import re

from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
EXCLUDED_PATHS = (
    "/api/auth/token/",
    "/api/auth/refresh/",
    "/api/auth/logout/",
    "/static/",
    "/media/",
    "/admin/jsi18n/",
)
SENSITIVE_KEYS = re.compile(r"(password|token|secret|authorization|api[_-]?key|fernet)", re.IGNORECASE)


def _sanitize(payload):
    if isinstance(payload, dict):
        return {key: ("***" if SENSITIVE_KEYS.search(str(key)) else _sanitize(value)) for key, value in payload.items()}
    if isinstance(payload, list):
        return [_sanitize(item) for item in payload]
    return payload


def _resolve_user(request):
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user
    header = request.META.get("HTTP_AUTHORIZATION", "")
    if header.startswith("Bearer "):
        try:
            from rest_framework_simplejwt.tokens import AccessToken
            from apps.accounts.models import User

            token = AccessToken(header.split(" ", 1)[1])
            return User.objects.filter(pk=token.get("user_id")).first()
        except Exception:
            return None
    return None


class AuditMiddleware(MiddlewareMixin):
    def process_response(self, request, response):
        try:
            if request.method not in MUTATING_METHODS:
                return response
            path = request.path or ""
            if not path.startswith("/api/") or path.startswith(EXCLUDED_PATHS):
                return response
            if path.startswith("/api/auth/register/"):
                return response

            user = _resolve_user(request)
            body = ""
            try:
                raw = request.body
                if raw and len(raw) < 20000:
                    content_type = request.META.get("CONTENT_TYPE", "")
                    if "json" in content_type:
                        body = json.dumps(_sanitize(json.loads(raw.decode("utf-8"))))[:4000]
                    elif "form" in content_type:
                        body = json.dumps(_sanitize(dict(request.POST)))[:4000]
            except Exception:
                body = ""

            parts = [p for p in path.strip("/").split("/") if p]
            resource_type = parts[1] if len(parts) > 1 else ""
            resource_id = parts[2] if len(parts) > 2 and parts[2].isdigit() else ""

            from apps.audit.models import AuditLog

            AuditLog.objects.create(
                organization=getattr(user, "organization", None) if user else None,
                user=user,
                action=request.method,
                resource_type=resource_type[:80],
                resource_id=resource_id,
                method=request.method,
                path=path[:500],
                status_code=getattr(response, "status_code", 0),
                ip_address=_client_ip(request),
                user_agent=request.META.get("HTTP_USER_AGENT", "")[:400],
                request_body=body,
            )
        except Exception:  # pragma: no cover - audit must never break requests
            logger.exception("Failed to write audit log for %s %s", getattr(request, "method", "?"), getattr(request, "path", "?"))
        return response


def _client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")
