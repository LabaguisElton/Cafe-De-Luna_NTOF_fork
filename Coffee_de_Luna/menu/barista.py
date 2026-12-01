"""Menu and recipes: barista."""

from decimal import Decimal
from django.core.exceptions import ValidationError
from django.utils import timezone
from menu.customizations import drink_capacity, plan_drink
from menu.models import BaristaPick, Product


def recipe_choices(product, rows):
    if not isinstance(rows, list) or len(rows) > 50:
        raise ValidationError("Choose valid extras for this drink.")
    ids = []
    for row in rows:
        if (
            not isinstance(row, dict)
            or type(row.get("id")) is not int
            or type(row.get("quantity")) is not int
            or row["id"] < 1
            or not 1 <= row["quantity"] <= 3
            or row["id"] in ids
        ):
            raise ValidationError("Check the extras and their portions per drink.")
        ids.append(row["id"])
    extras = {
        p.pk: p
        for p in Product.objects.filter(pk__in=ids).prefetch_related("recipe_items__ingredient")
    }
    if len(extras) != len(ids):
        raise ValidationError(
            "An extra in this recipe is no longer available. Remove it or choose another."
        )
    choices = [(extras[row["id"]], row["quantity"]) for row in rows]
    plan = plan_drink(product, choices)
    return choices, plan


def featured_pick():
    pick = (
        BaristaPick.objects.select_related("product__category")
        .prefetch_related("product__recipe_items__ingredient")
        .first()
    )
    if (
        not pick
        or not pick.is_active
        or (pick.show_until and pick.show_until < timezone.localdate())
    ):
        return None
    if not pick.product_id or not pick.product.is_active or pick.product.is_add_on:
        return None
    pick.available = False
    pick.recipe_lines = []
    pick.current_price = None
    try:
        choices, plan = recipe_choices(pick.product, pick.extras)
        pick.recipe_lines = [
            {
                "label": part["name"],
                "quantity": part["portions"],
                "price": part["product"].price * part["portions"],
            }
            for part in plan[1:]
        ]
        pick.summary = plan[0].get("summary", "")
        pick.current_price = pick.product.price + sum(
            (extra.price * qty for extra, qty in choices), Decimal("0")
        )
        pick.available = drink_capacity(pick.product, choices) > 0
    except ValidationError:
        # A removed extra must never silently become a different featured recipe.
        pick.summary = "This recipe is taking a little break."
    return pick
