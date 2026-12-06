from celery import shared_task
from django.utils import timezone

from apps.profiling.models import DataProfile
from apps.profiling.services import profile_dataset


@shared_task(bind=True)
def profile_dataset_task(self, profile_id, user_id=None):
    from apps.accounts.models import User

    profile = DataProfile.objects.select_related("dataset__data_source", "dataset__organization").get(pk=profile_id)
    user = User.objects.filter(pk=user_id).first() if user_id else None
    profile_dataset(profile, user=user)
    return {"profile_id": profile.pk, "status": profile.status, "quality_score": profile.quality_score}
