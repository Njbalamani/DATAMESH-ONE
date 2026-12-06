from celery import shared_task

from apps.catalog.models import Dataset
from apps.quality.engine import evaluate_rule, run_dataset_rules
from apps.quality.models import QualityRule


@shared_task(bind=True)
def run_quality_rule_task(self, rule_id, user_id=None):
    from apps.accounts.models import User

    rule = QualityRule.objects.select_related("dataset__data_source", "dataset__organization").get(pk=rule_id)
    user = User.objects.filter(pk=user_id).first() if user_id else None
    run = evaluate_rule(rule, user=user)
    return {"run_id": run.pk, "status": run.status, "score": run.score}


@shared_task(bind=True)
def run_dataset_quality_task(self, dataset_id, user_id=None):
    from apps.accounts.models import User

    dataset = Dataset.objects.select_related("data_source", "organization").get(pk=dataset_id)
    user = User.objects.filter(pk=user_id).first() if user_id else None
    runs = run_dataset_rules(dataset, user=user)
    return {"runs": len(runs), "statuses": [r.status for r in runs]}
