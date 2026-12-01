"""Orders and payments records. Existing table names preserve database upgrades."""

import uuid
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from core.constants import ZERO


class Order(models.Model):
    STATUS = [
        ("pending", "Pending"),
        ("preparing", "Preparing"),
        ("ready", "Ready"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]
    TYPES = [("dine_in", "Dine in"), ("takeaway", "Takeaway"), ("pickup", "Pickup")]
    PAYMENT = [("cash", "Cash"), ("gcash", "GCash · manual"), ("card", "Card · external terminal")]
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    submission_key = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    customer_name = models.CharField(max_length=100, default="Walk-in guest")
    phone = models.CharField(max_length=30, blank=True)
    order_type = models.CharField(max_length=12, choices=TYPES, default="dine_in")
    table_number = models.CharField(max_length=12, blank=True)
    source = models.CharField(
        max_length=10, choices=[("pos", "Counter"), ("online", "Online")], default="pos"
    )
    status = models.CharField(max_length=12, choices=STATUS, default="pending")
    payment_method = models.CharField(max_length=10, choices=PAYMENT, default="cash")
    paid = models.BooleanField(default=False)
    refund_due = models.BooleanField(default=False)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    amount_tendered = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    notes = models.CharField(max_length=400, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="customer_orders",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cafe_order"
        ordering = ["-created_at"]

    @property
    def number(self):
        return f"CDL-{self.pk:05d}"

    @property
    def change(self):
        return (
            max(ZERO, self.amount_tendered - self.total) if self.payment_method == "cash" else ZERO
        )

    @property
    def drink_count(self):
        return sum(item.quantity for item in self.items.all() if item.parent_item_id is None)

    def __str__(self):
        return self.number


class OrderItem(models.Model):
    order = models.ForeignKey("orders.Order", related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey("menu.Product", null=True, on_delete=models.SET_NULL)
    parent_item = models.ForeignKey(
        "self", null=True, blank=True, related_name="add_ons", on_delete=models.CASCADE
    )
    customization_summary = models.CharField(max_length=400, blank=True)
    name = models.CharField(max_length=100)
    quantity = models.PositiveSmallIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=4, default=0)

    class Meta:
        db_table = "cafe_orderitem"
        ordering = ["pk"]

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class OrderIngredient(models.Model):
    """A recipe snapshot so cancellation remains correct after recipe edits."""

    order = models.ForeignKey(
        "orders.Order", related_name="ingredients_used", on_delete=models.CASCADE
    )
    ingredient = models.ForeignKey("inventory.Ingredient", on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=13, decimal_places=3)

    class Meta:
        db_table = "cafe_orderingredient"
        constraints = [
            models.UniqueConstraint(fields=["order", "ingredient"], name="unique_order_ingredient")
        ]


class OrderEvent(models.Model):
    order = models.ForeignKey("orders.Order", related_name="events", on_delete=models.CASCADE)
    message = models.CharField(max_length=250)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cafe_orderevent"
        ordering = ["-created_at", "-pk"]
