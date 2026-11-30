"""Café service: services."""
from core.models import CafeSettings
from django.utils import timezone




def shop_settings():
    # A public page never writes a settings row just because somebody visited.
    return CafeSettings.objects.select_related('spotlight').first() or CafeSettings()


def active_spotlight(settings):
    product = settings.spotlight
    if not product or not product.is_active or product.is_add_on:
        return None
    if settings.spotlight_until and settings.spotlight_until < timezone.localdate():
        return None
    return product
