"""Menu and recipes: popularity."""

from collections import defaultdict
from datetime import datetime
from datetime import time
from datetime import timedelta
from django.db.models import Q
from django.db.models import Sum
from django.utils import timezone
from menu.customizations import drink_capacity
from menu.models import Product
from orders.models import OrderItem


def popular_drinks(products=None, capacities=None):
    """Rank shared menu names across sizes/flavours, using the café's local dates.

    Counters include drink quantities from counter and online sales. Extras,
    unpaid/cancelled orders, future completions and deleted products do not rank.
    Cards open a current variant, whose price/stock is checked at checkout.
    """
    today = timezone.localdate()
    zone = timezone.get_current_timezone()
    midnight = timezone.make_aware(datetime.combine(today, time.min), zone)
    start = midnight - timedelta(days=29)
    end = midnight + timedelta(days=1)
    sales = (
        OrderItem.objects.filter(
            parent_item__isnull=True,
            product__is_add_on=False,
            order__paid=True,
            order__status="completed",
            order__completed_at__gte=start,
            order__completed_at__lt=end,
        )
        .order_by()
        .values("product_id", "product__category_id", "product__menu_name", "product__name")
        .annotate(
            period_units=Sum("quantity"),
            today_units=Sum("quantity", filter=Q(order__completed_at__gte=midnight)),
        )
    )
    totals = defaultdict(lambda: {"period": 0, "today": 0})
    variant_totals = {}
    for sale in sales:
        key = (sale["product__category_id"], sale["product__menu_name"] or sale["product__name"])
        totals[key]["period"] += sale["period_units"] or 0
        totals[key]["today"] += sale["today_units"] or 0
        variant_totals[sale["product_id"]] = {
            "period": sale["period_units"] or 0,
            "today": sale["today_units"] or 0,
        }

    if products is None:
        products = list(
            Product.objects.filter(is_active=True)
            .filter(Q(is_add_on=False) | Q(customization_type="milk"))
            .select_related("category")
            .prefetch_related("recipe_items__ingredient")
        )
    milks = [p for p in products if p.is_active and p.is_add_on and p.customization_type == "milk"]
    groups = defaultdict(list)
    availability = {}
    for product in products:
        if product.is_add_on or not product.is_active:
            continue
        key = (product.category_id, product.menu_name or product.name)
        if key not in totals:
            continue
        groups[key].append(product)
        if capacities is not None and product.pk in capacities:
            capacity = capacities[product.pk]
        else:
            capacity = max(
                [product.capacity] + [drink_capacity(product, [(milk, 1)]) for milk in milks]
            )
        availability[product.pk] = capacity > 0

    def ranking(period, limit):
        cards = []
        for key, variants in groups.items():
            count = totals[key][period]
            if not count:
                continue
            # Prefer an available variant, then the most ordered size/flavour in
            # this period. The visible card names the variant and its base price.
            selected = sorted(
                variants,
                key=lambda p: (
                    not availability[p.pk],
                    -variant_totals.get(p.pk, {}).get(period, 0),
                    p.price,
                    p.pk,
                ),
            )[0]
            cards.append(
                {
                    "name": key[1],
                    "category": selected.category.name,
                    "category_id": key[0],
                    "product": selected,
                    "count": count,
                    "available": availability[selected.pk],
                }
            )
        cards.sort(key=lambda card: (-card["count"], card["name"].casefold(), card["category_id"]))
        return cards[:limit]

    return {
        "hot_today": ranking("today", 3),
        "best_sellers": ranking("period", 4),
        "popular_today": today,
        "popular_since": today - timedelta(days=29),
    }
