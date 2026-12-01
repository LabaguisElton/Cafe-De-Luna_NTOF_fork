"""Customer experience records. Existing table names preserve database upgrades."""

import uuid
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from core.constants import ZERO


class TasteProfile(models.Model):
    MOODS = [
        ("any", "Surprise me"),
        ("warm", "Something warm"),
        ("iced", "An iced favourite"),
        ("blended", "A blended treat"),
        ("tea", "A fruit tea moment"),
    ]
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="taste_profile"
    )
    mood = models.CharField(max_length=10, choices=MOODS, default="any")
    favourite_category = models.ForeignKey(
        "menu.Category", null=True, blank=True, on_delete=models.SET_NULL
    )

    class Meta:
        db_table = "cafe_tasteprofile"


class SavedCup(models.Model):
    """Account-owned drink choices. Prices are always resolved at checkout."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_cups"
    )
    name = models.CharField(max_length=60)
    product = models.ForeignKey("menu.Product", null=True, on_delete=models.SET_NULL)
    product_name = models.CharField(max_length=100)
    summary = models.CharField(max_length=500, blank=True)
    quantity = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(99)]
    )
    extras = models.JSONField(default=list)
    fingerprint = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cafe_savedcup"
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["user", "fingerprint"], name="one_saved_configuration"),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1, quantity__lte=99),
                name="saved_cup_valid_quantity",
            ),
        ]


class DrinkReview(models.Model):
    """Private tasting notes; the customer explicitly chooses to share feedback."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="drink_reviews"
    )
    order_item = models.OneToOneField(
        "orders.OrderItem", on_delete=models.CASCADE, related_name="tasting_note"
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    note = models.CharField(max_length=300, blank=True)
    share_with_team = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cafe_drinkreview"
        ordering = ["-updated_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name="drink_rating_range"
            )
        ]
