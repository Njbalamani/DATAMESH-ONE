import logging

from celery import shared_task
from django.utils import timezone

from services.connectors import get_connector
from services.discovery import discover_source as run_discovery
from .models import ConnectionTest, DataConnection, DataSource

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def test_connection_task(self, source_id):
    try:
        source = DataSource.objects.get(pk=source_id)
        connection = source.connection
        connector = get_connector(source)
        success, message, latency = connector.test()
    except Exception as exc:
        logger.exception("Async connection test failed for source %s", source_id)
        try:
            connection = DataConnection.objects.get(data_source_id=source_id)
            connection.status = DataConnection.STATUS_FAILED
            connection.last_tested_at = timezone.now()
            connection.last_test_message = str(exc)[:500]
            connection.save(update_fields=["status", "last_tested_at", "last_test_message"])
            ConnectionTest.objects.create(connection=connection, success=False, message=str(exc)[:500])
        except DataConnection.DoesNotExist:
            pass
        return {"success": False, "message": str(exc)}

    connection.status = DataConnection.STATUS_OK if success else DataConnection.STATUS_FAILED
    connection.last_tested_at = timezone.now()
    connection.last_test_message = message
    connection.save(update_fields=["status", "last_tested_at", "last_test_message"])
    ConnectionTest.objects.create(connection=connection, success=success, message=message, latency_ms=latency)
    return {"success": success, "message": message, "latency_ms": latency}


@shared_task(bind=True)
def discover_source_task(self, source_id, user_id=None):
    from apps.accounts.models import User

    source = DataSource.objects.get(pk=source_id)
    user = User.objects.filter(pk=user_id).first() if user_id else None
    summary = run_discovery(source, user=user)
    logger.info("Discovery for source %s finished: %s", source_id, summary)
    return summary
