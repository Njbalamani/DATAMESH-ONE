from django.utils import timezone

from apps.alerts.models import Alert


def create_alert(organization, title, message, alert_type, severity, dedup_key="", **links):
    if dedup_key:
        alert = Alert.objects.filter(organization=organization, dedup_key=dedup_key).first()
        if alert:
            if alert.status != Alert.RESOLVED:
                return alert, False
            alert.status = Alert.OPEN
            alert.title = title
            alert.message = message
            alert.severity = severity
            alert.resolved_at = None
            alert.resolved_by = None
            alert.save()
            return alert, False
    alert = Alert.objects.create(
        organization=organization,
        title=title,
        message=message,
        alert_type=alert_type,
        severity=severity,
        dedup_key=dedup_key,
        **links,
    )
    return alert, True


def resolve_alert(organization, dedup_key, user=None):
    alert = Alert.objects.filter(
        organization=organization, dedup_key=dedup_key, status__in=[Alert.OPEN, Alert.ACKNOWLEDGED]
    ).first()
    if not alert:
        return False
    alert.status = Alert.RESOLVED
    alert.resolved_at = timezone.now()
    alert.resolved_by = user
    alert.save(update_fields=["status", "resolved_at", "resolved_by"])
    return True
