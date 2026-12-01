"""Inventory records. Existing table names preserve database upgrades."""

import uuid
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from core.constants import ZERO


class Ingredient(models.Model):
    UNIT_CHOICES = [("g", "Grams (g)"), ("ml", "Milliliters (ml)"), ("pcs", "Pieces (pcs)")]
    STORAGE_CHOICES = [
        ("unspecified", "Not specified"),
        ("dry", "Dry / shelf-stable"),
        ("chilled", "Chilled"),
        ("frozen", "Frozen"),
        ("packaging", "Packaging"),
    ]
    name = models.CharField(max_length=100, unique=True)
    sku = models.CharField(max_length=30, unique=True)
    unit = models.CharField(max_length=5, choices=UNIT_CHOICES)
    storage_type = models.CharField(max_length=15, choices=STORAGE_CHOICES, default="unspecified")
    notes = models.CharField(max_length=250, blank=True)
    is_estimated = models.BooleanField(default=False, verbose_name="Stock and cost are estimates")
    quantity = models.DecimalField(
        max_digits=13, decimal_places=3, default=0, validators=[MinValueValidator(ZERO)]
    )
    reorder_level = models.DecimalField(
        max_digits=13, decimal_places=3, default=0, validators=[MinValueValidator(ZERO)]
    )
    cost_per_unit = models.DecimalField(
        max_digits=12, decimal_places=4, default=0, validators=[MinValueValidator(ZERO)]
    )
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cafe_ingredient"
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gte=0), name="stock_nonnegative"),
            models.CheckConstraint(
                condition=models.Q(cost_per_unit__gte=0), name="cost_nonnegative"
            ),
        ]

    @property
    def low_stock(self):
        return self.quantity <= self.reorder_level

    @property
    def stock_value(self):
        return self.quantity * self.cost_per_unit

    def __str__(self):
        return f"{self.name} ({self.unit})"


class StockMovement(models.Model):
    KIND = [
        ("opening", "Opening balance"),
        ("receive", "Stock added"),
        ("sale", "Order reservation"),
        ("return", "Order cancellation"),
        ("waste", "Waste / spoilage"),
        ("adjust", "Stock adjustment"),
    ]
    ingredient = models.ForeignKey(
        "inventory.Ingredient", related_name="movements", on_delete=models.PROTECT
    )
    kind = models.CharField(max_length=12, choices=KIND)
    quantity = models.DecimalField(max_digits=13, decimal_places=3)
    balance_after = models.DecimalField(max_digits=13, decimal_places=3)
    order = models.ForeignKey("orders.Order", null=True, blank=True, on_delete=models.PROTECT)
    note = models.CharField(max_length=250)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cafe_stockmovement"
        ordering = ["-created_at", "-pk"]


class Purchase(models.Model):
    """Stock added directly to inventory; the existing table preserves receipt history."""

    ingredient = models.ForeignKey("inventory.Ingredient", on_delete=models.PROTECT)
    quantity = models.DecimalField(
        max_digits=13, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    unit_cost = models.DecimalField(
        max_digits=12, decimal_places=4, validators=[MinValueValidator(ZERO)]
    )
    reference = models.CharField(max_length=80, blank=True)
    notes = models.CharField(max_length=250, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cafe_purchase"
        ordering = ["-created_at"]
        verbose_name = "stock addition"
        verbose_name_plural = "stock additions"

    @property
    def total(self):
        return self.quantity * self.unit_cost
