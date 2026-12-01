from django.apps import AppConfig


class LegacyCafeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "legacy"
    label = "cafe"
    verbose_name = "Database upgrade history"
