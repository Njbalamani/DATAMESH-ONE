from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    label = "accounts"
    verbose_name = "Accounts and Access Control"

    def ready(self):
        from . import signals  # noqa: F401
        post_migrate.connect(signals.seed_roles_and_permissions, sender=self)
