"""Dashboards and reports: analytics."""

from datetime import timedelta
from decimal import Decimal
from django.db.models import Sum
from django.db.models.functions import TruncDate
from orders.models import Order


def sales_for(queryset):
    return queryset.filter(status="completed", paid=True).aggregate(total=Sum("total"))[
        "total"
    ] or Decimal("0")


def chart_days(start, end):
    daily_sales = (
        Order.objects.filter(status="completed", paid=True, completed_at__date__range=[start, end])
        .order_by()
        .annotate(day=TruncDate("completed_at"))
        .values("day")
        .annotate(total=Sum("total"))
    )
    totals = {row["day"]: row["total"] for row in daily_sales}
    rows = []
    current = start
    while current <= end:
        amount = totals.get(current, Decimal("0"))
        rows.append({"label": current.strftime("%a"), "date": current, "amount": amount})
        current += timedelta(days=1)
    maximum = max([row["amount"] for row in rows] + [Decimal("1")])
    for row in rows:
        row["height"] = max(2, round(float(row["amount"] / maximum) * 100))
    return rows
