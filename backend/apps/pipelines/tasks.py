import logging

from celery import shared_task
from croniter import croniter
from django.utils import timezone

from .engine import execute_pipeline
from .models import Pipeline, PipelineExecution

logger = logging.getLogger(__name__)


@shared_task(bind=True)
def run_pipeline_task(self, execution_id, user_id=None):
    from apps.accounts.models import User

    execution = PipelineExecution.objects.select_related("pipeline__source_dataset__data_source").get(pk=execution_id)
    user = User.objects.filter(pk=user_id).first() if user_id else None
    execute_pipeline(execution, user=user)
    return {"execution_id": execution.pk, "status": execution.status, "rows_written": execution.rows_written}


@shared_task(bind=True)
def run_due_pipelines(self):
    now = timezone.now()
    dispatched = []
    for pipeline in Pipeline.objects.filter(is_active=True).exclude(schedule=""):
        try:
            base = pipeline.last_run_at or pipeline.created_at
            next_run = croniter(pipeline.schedule, base).get_next(type(base))
        except Exception:
            logger.warning("Invalid cron schedule for pipeline %s", pipeline.pk)
            continue
        if next_run <= now:
            execution = PipelineExecution.objects.create(
                pipeline=pipeline, trigger=PipelineExecution.TRIGGER_SCHEDULE
            )
            run_pipeline_task.delay(execution.pk)
            dispatched.append(execution.pk)
    return {"dispatched": dispatched}
