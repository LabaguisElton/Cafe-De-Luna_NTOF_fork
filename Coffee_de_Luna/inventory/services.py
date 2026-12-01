"""Inventory: services."""

from core.numbers import decimal_quantity
from decimal import Decimal
from decimal import InvalidOperation
from django.core.exceptions import ValidationError
from django.db import transaction
from inventory.models import Ingredient, StockMovement


def _movement(ingredient, delta, kind, user, note, order=None):
    """Caller must hold the ingredient lock within an atomic transaction."""
    new_balance = ingredient.quantity + delta
    if new_balance < 0:
        raise ValidationError(
            f"Not enough {ingredient.name}. Available: {ingredient.quantity:g} {ingredient.unit}."
        )
    ingredient.quantity = new_balance
    ingredient.save(update_fields=["quantity", "updated_at"])
    StockMovement.objects.create(
        ingredient=ingredient,
        quantity=delta,
        balance_after=new_balance,
        kind=kind,
        user=user,
        note=note,
        order=order,
    )


@transaction.atomic
def adjust_stock(ingredient_id, delta, kind, user, note):
    if kind not in ["opening", "adjust", "waste"]:
        raise ValidationError("Invalid stock movement.")
    delta = decimal_quantity(delta)
    if not delta or not note.strip():
        raise ValidationError("Enter a non-zero quantity and a reason.")
    if kind == "waste" and delta > 0:
        raise ValidationError("Waste must reduce stock.")
    ingredient = Ingredient.objects.select_for_update().get(pk=ingredient_id)
    _movement(ingredient, delta, kind, user, note.strip()[:250])
    return ingredient


@transaction.atomic
def add_stock(purchase, user):
    ingredient = Ingredient.objects.select_for_update().get(pk=purchase.ingredient_id)
    if not ingredient.is_active:
        raise ValidationError("Choose an active ingredient.")
    quantity = decimal_quantity(purchase.quantity)
    # Resolve a blank cost under the stock lock, using the latest balance/cost.
    try:
        cost = (
            ingredient.cost_per_unit
            if purchase.unit_cost is None
            else Decimal(str(purchase.unit_cost))
        )
        if not cost.is_finite() or cost < 0 or cost > Decimal("99999999.9999"):
            raise ValueError
        if cost != cost.quantize(Decimal("0.0001")):
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError("Enter a non-negative unit cost with up to four decimal places.")
    if quantity <= 0:
        raise ValidationError("The quantity to add must be greater than zero.")
    purchase.unit_cost = cost
    new_cost = (ingredient.stock_value + quantity * purchase.unit_cost) / (
        ingredient.quantity + quantity
    )
    ingredient.cost_per_unit = new_cost.quantize(Decimal("0.0001"))
    ingredient.save(update_fields=["cost_per_unit"])
    purchase.received_by = user
    purchase.save()
    detail = purchase.notes or purchase.reference
    note = f"Stock addition #{purchase.pk}" + (f" · {detail}" if detail else "")
    _movement(ingredient, quantity, "receive", user, note[:250])
    return purchase
