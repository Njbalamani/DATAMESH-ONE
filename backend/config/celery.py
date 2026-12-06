import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("datameshone")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks(lambda: ["apps.accounts", "apps.sources", "apps.catalog", "apps.profiling", "apps.quality", "apps.lineage", "apps.pipelines", "apps.governance", "apps.alerts", "apps.audit", "apps.analytics"])


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f"Request: {self.request!r}")
