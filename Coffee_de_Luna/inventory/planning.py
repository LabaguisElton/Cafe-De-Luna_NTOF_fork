"""Inventory: planning."""

from datetime import timedelta
from decimal import Decimal
from decimal import ROUND_CEILING
from django.db.models import Sum
from django.utils import timezone
from inventory.models import Ingredient
from orders.models import OrderIngredient


def restock_plan(days=7):
    today = timezone.localdate()
    start = today - timedelta(days=6)
    usage = dict(
        OrderIngredient.objects.filter(
            order__paid=True,
            order__status="completed",
            order__completed_at__date__range=[start, today],
        )
        .values("ingredient_id")
        .annotate(used=Sum("quantity"))
        .values_list("ingredient_id", "used")
    )
    rows = []
    for ingredient in Ingredient.objects.filter(is_active=True):
        used = usage.get(ingredient.pk, Decimal("0"))
        daily = used / 7
        target = max(ingredient.reorder_level, daily * days)
        precision = Decimal("1") if ingredient.unit == "pcs" else Decimal(".001")
        suggested = max(Decimal("0"), target - ingredient.quantity).quantize(
            precision, rounding=ROUND_CEILING
        )
        rows.append(
            {
                "ingredient": ingredient,
                "used": used,
                "daily": daily,
                "target": target,
                "cover": ingredient.quantity / daily if daily else None,
                "suggested": suggested,
                "estimated_cost": suggested * ingredient.cost_per_unit,
            }
        )
    rows.sort(
        key=lambda r: (
            r["suggested"] <= 0,
            r["ingredient"].quantity > r["ingredient"].reorder_level,
            r["cover"] if r["cover"] is not None else Decimal("999999"),
            r["ingredient"].name,
        )
    )
    return rows
