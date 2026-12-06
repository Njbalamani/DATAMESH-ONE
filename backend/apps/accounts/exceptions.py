import logging

from django.core.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled API error", exc_info=exc)
        return Response({"detail": "An unexpected error occurred."}, status=500)
    if response.status_code == 403 and not isinstance(exc, PermissionDenied):
        response.data = {"detail": "You do not have permission to perform this action."}
    return response
