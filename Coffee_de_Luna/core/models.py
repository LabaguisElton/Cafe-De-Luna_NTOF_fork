"""Café service records. Existing table names preserve database upgrades."""

import uuid
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from core.constants import ZERO


class CafeSettings(models.Model):
    """One shop-wide service switch and an owner-curated house pick."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    accepting_orders = models.BooleanField(default=True, verbose_name="Accept online orders")
    service_message = models.CharField(max_length=180, blank=True)
    pickup_estimate_minutes = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(180)],
        help_text="Optional team estimate, in minutes. Leave blank if unknown.",
    )
    spotlight = models.ForeignKey("menu.Product", null=True, blank=True, on_delete=models.SET_NULL)
    spotlight_title = models.CharField(max_length=60, blank=True)
    spotlight_note = models.CharField(max_length=180, blank=True)
    spotlight_until = models.DateField(
        null=True, blank=True, help_text="Optional last day to show the house pick."
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cafe_cafesettings"
        constraints = [
            models.CheckConstraint(condition=models.Q(pk=1), name="one_cafe_settings"),
            models.CheckConstraint(
                condition=models.Q(pickup_estimate_minutes__isnull=True)
                | models.Q(pickup_estimate_minutes__gte=1, pickup_estimate_minutes__lte=180),
                name="valid_pickup_estimate",
            ),
        ]
