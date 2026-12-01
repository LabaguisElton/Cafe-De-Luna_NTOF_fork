"""Customer experience: services."""

from customers.models import DrinkReview, TasteProfile
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db.models import Count
from menu.customizations import drink_capacity, plan_drink
from menu.models import Product
from orders.models import Order, OrderItem
import hashlib
import json


def snapshot_configuration(item):
    """Only trusted order snapshots supply saved choices; no client-supplied extras."""
    extras = []
    for child in item.add_ons.all():
        if not item.quantity or child.quantity % item.quantity:
            raise ValidationError(
                "This older selection cannot be saved. Please customise a fresh cup."
            )
        extras.append({"id": child.product_id, "quantity": child.quantity // item.quantity})
    extras.sort(key=lambda row: (row["id"] is None, row["id"] or 0, row["quantity"]))
    payload = [item.product_id or item.name, item.quantity, extras, item.customization_summary]
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return {
        "product": item.product,
        "product_name": item.name,
        "quantity": item.quantity,
        "summary": item.customization_summary,
        "extras": extras,
        "fingerprint": fingerprint,
    }


def saved_cup_lines(cup, products=None):
    """Validate every saved extra and the current recipe before drafting a basket."""
    if products is None:
        ids = [cup.product_id] + [row.get("id") for row in cup.extras]
        products = {
            p.pk: p
            for p in Product.objects.filter(pk__in=[i for i in ids if i]).prefetch_related(
                "recipe_items__ingredient"
            )
        }
    product = products.get(cup.product_id)
    if not product or not product.is_active or product.is_add_on:
        raise ValidationError(
            "This usual is currently off the menu. Choose a fresh cup from the menu."
        )
    choices = []
    for row in cup.extras:
        extra = products.get(row.get("id"))
        if not extra or not isinstance(row.get("quantity"), int):
            raise ValidationError(
                "An extra in this usual is no longer available. Please customise a fresh cup."
            )
        choices.append((extra, row["quantity"]))
    plan_drink(product, choices)
    if drink_capacity(product, choices) < cup.quantity:
        raise ValidationError(
            "There is not enough stock for this usual right now. You can keep it saved for next"
            " time."
        )
    return [{"id": product.pk, "quantity": cup.quantity, "add_ons": cup.extras}]


def prepare_shelf(cups):
    ids = {cup.product_id for cup in cups}
    ids.update(extra.get("id") for cup in cups for extra in cup.extras)
    products = {
        p.pk: p
        for p in Product.objects.filter(pk__in=[i for i in ids if i]).prefetch_related(
            "recipe_items__ingredient"
        )
    }
    for cup in cups:
        try:
            saved_cup_lines(cup, products)
            cup.available = True
            cup.current_total = (
                cup.product.price
                + sum((products[e["id"]].price * e["quantity"] for e in cup.extras), Decimal("0"))
            ) * cup.quantity
        except ValidationError as exc:
            cup.available, cup.unavailable_reason = False, " ".join(exc.messages)
    return cups


def coffee_journey(user):
    completed = Order.objects.filter(customer=user, paid=True, status="completed").count()
    phases = [
        (0, "New Moon", "A new coffee story"),
        (1, "Crescent Moon", "A familiar little ritual"),
        (3, "Half Moon", "Making yourself at home"),
        (6, "Gibbous Moon", "A well-loved coffee corner"),
        (10, "Full Moon", "A little more Luna in your day"),
    ]
    index = max(i for i, phase in enumerate(phases) if completed >= phase[0])
    threshold, name, caption = phases[index]
    next_phase = phases[index + 1] if index + 1 < len(phases) else None
    return {
        "count": completed,
        "name": name,
        "caption": caption,
        "phase": index,
        "progress_count": min(10, completed),
        "percent": min(100, completed * 10),
        "remaining": next_phase[0] - completed if next_phase else 0,
        "next_name": next_phase[1] if next_phase else "",
        "saved": user.saved_cups.exists(),
        "journaled": user.drink_reviews.exists(),
    }


def moonlight_picks(user, limit=4):
    profile = TasteProfile.objects.filter(user=user).first() or TasteProfile(user=user)
    history = dict(
        OrderItem.objects.filter(
            order__customer=user,
            order__paid=True,
            order__status="completed",
            parent_item__isnull=True,
            product__is_add_on=False,
        )
        .values("product__category_id")
        .annotate(visits=Count("id"))
        .values_list("product__category_id", "visits")
    )
    loved_ids = set(
        DrinkReview.objects.filter(user=user, rating__gte=4).values_list(
            "order_item__product_id", flat=True
        )
    )
    saved_ids = set(user.saved_cups.values_list("product_id", flat=True))
    picks = []
    for product in (
        Product.objects.filter(is_active=True, is_add_on=False)
        .select_related("category")
        .prefetch_related("recipe_items__ingredient")
    ):
        if product.capacity < 1:
            continue
        score, reason = 0, "A house recipe to explore"
        if product.category_id in history:
            score, reason = min(6, history[product.category_id]), "From a collection you return to"
        if profile.favourite_category_id == product.category_id:
            score += 10
            reason = "From your favourite collection"
        variant = (product.variant_label + " " + product.name).lower()
        matches = (
            (profile.mood == "warm" and "hot" in variant)
            or (profile.mood == "iced" and ("iced" in variant or product.artwork == "iced"))
            or (profile.mood == "blended" and product.artwork == "frappe")
            or (profile.mood == "tea" and product.artwork == "fruit_tea")
        )
        if matches:
            score += 15
            reason = "Matches your coffee mood"
        if product.pk in saved_ids:
            score += 3
            reason = "A drink on your usuals shelf"
        if product.pk in loved_ids:
            score += 20
            reason = "You rated this cup highly"
        product.pick_reason = reason
        picks.append((score, product))
    picks.sort(key=lambda row: (-row[0], row[1].category.sort_order, row[1].name))
    selected, seen = [], set()
    for _, product in picks:
        key = (product.category_id, product.menu_name or product.name)
        if key not in seen:
            selected.append(product)
            seen.add(key)
        if len(selected) == limit:
            break
    return selected
