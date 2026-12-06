from celery import shared_task


@shared_task(bind=True)
def run_monitoring_checks(self):
    from apps.alerts.monitoring import run_monitoring_checks as run

    return run()
