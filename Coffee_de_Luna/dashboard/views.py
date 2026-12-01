"""Dashboards and reports: views."""

from accounts.permissions import admin_required, is_admin, manager_required, staff_required
from dashboard.analytics import chart_days, sales_for
from datetime import date
from datetime import timedelta
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Count
from django.db.models import DecimalField
from django.db.models import F
from django.db.models import Q
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import redirect
from django.shortcuts import render
from django.utils import timezone
from inventory.models import Ingredient
from menu.models import Product
from orders.models import Order, OrderEvent, OrderItem
import csv


@staff_required
def dashboard(request):
    if is_admin(request.user):
        return redirect("admin_dashboard")
    today = timezone.localdate()
    orders = Order.objects.filter(created_at__date=today)
    revenue = sales_for(Order.objects.filter(completed_at__date=today))
    completed = Order.objects.filter(
        status="completed", paid=True, completed_at__date=today
    ).count()
    best = (
        OrderItem.objects.filter(
            order__status="completed", order__completed_at__date=today, parent_item__isnull=True
        )
        .exclude(product__is_add_on=True)
        .values("name", "product__artwork")
        .annotate(sold=Sum("quantity"))
        .order_by("-sold")[:4]
    )
    context = {
        "page": "dashboard",
        "today": today,
        "revenue": revenue,
        "order_count": orders.exclude(status="cancelled").count(),
        "completed_count": completed,
        "average": revenue / completed if completed else 0,
        "recent_orders": Order.objects.prefetch_related("items")[:5],
        "low_stock": Ingredient.objects.filter(is_active=True, quantity__lte=F("reorder_level"))[
            :5
        ],
        "best_sellers": best,
        "chart": chart_days(today - timedelta(days=6), today),
        "week_revenue": sales_for(
            Order.objects.filter(completed_at__date__gte=today - timedelta(days=6))
        ),
    }
    return render(request, "dashboard/dashboard.html", context)


@admin_required
def admin_dashboard(request):
    """Owner's dashboard: period sales are based on paid order completion dates.

    Queue, inventory, and team figures describe the current state of the café,
    independently of the selected sales period. No operational data is changed.
    """
    today = timezone.localdate()
    days = 30 if request.GET.get("period") == "30" else 7
    start = today - timedelta(days=days - 1)
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=days - 1)
    completed_orders = Order.objects.filter(
        status="completed", paid=True, completed_at__date__range=[start, today]
    )
    sales = completed_orders.aggregate(total=Sum("total"), count=Count("id"))
    revenue = sales["total"] or Decimal("0")
    previous_revenue = sales_for(
        Order.objects.filter(completed_at__date__range=[previous_start, previous_end])
    )
    change = (
        ((revenue - previous_revenue) / previous_revenue * 100).quantize(Decimal("0.1"))
        if previous_revenue
        else None
    )
    items = OrderItem.objects.filter(order__in=completed_orders)
    recipe_cost = items.aggregate(
        total=Sum(
            F("unit_cost") * F("quantity"),
            output_field=DecimalField(max_digits=20, decimal_places=4),
        )
    )["total"] or Decimal("0")

    # One grouped query supplies the full open queue, including older orders.
    open_orders = Order.objects.filter(status__in=["pending", "preparing", "ready"])
    counts = {
        row["status"]: row["count"]
        for row in open_orders.values("status").annotate(count=Count("id"))
    }
    queue = [
        {"status": value, "label": label, "count": counts.get(value, 0)}
        for value, label in Order.STATUS
        if value in ["pending", "preparing", "ready"]
    ]
    unpaid = open_orders.filter(paid=False).aggregate(count=Count("id"), total=Sum("total"))
    refunds = Order.objects.filter(refund_due=True).aggregate(count=Count("id"), total=Sum("total"))
    inventory = Ingredient.objects.filter(is_active=True)
    low_stock = inventory.filter(quantity__lte=F("reorder_level"))
    stock_value = inventory.aggregate(
        total=Sum(
            F("quantity") * F("cost_per_unit"),
            output_field=DecimalField(max_digits=20, decimal_places=4),
        )
    )["total"] or Decimal("0")

    best_sellers = list(
        items.filter(parent_item__isnull=True)
        .exclude(product__is_add_on=True)
        .values("name", "product__artwork")
        .annotate(sold=Sum("quantity"), item_sales=Sum(F("unit_price") * F("quantity")))
        .order_by("-sold", "name")[:4]
    )
    most_sold = max([row["sold"] for row in best_sellers] + [1])
    for row in best_sellers:
        row["width"] = round(row["sold"] / most_sold * 100)
    payment_labels = dict(Order.PAYMENT)
    payments = list(
        completed_orders.values("payment_method")
        .annotate(total=Sum("total"), count=Count("id"))
        .order_by("-total", "payment_method")
    )
    for row in payments:
        row["label"] = payment_labels.get(row["payment_method"], row["payment_method"])
        row["percent"] = round(row["total"] / revenue * 100) if revenue else 0

    context = {
        "page": "admin_dashboard",
        "period": str(days),
        "period_days": days,
        "start": start,
        "end": today,
        "today": today,
        "revenue": revenue,
        "completed_count": sales["count"],
        "recipe_cost": recipe_cost,
        "gross_profit": revenue - recipe_cost,
        "average_order": revenue / sales["count"] if sales["count"] else Decimal("0"),
        "previous_revenue": previous_revenue,
        "revenue_change": change,
        "trend_direction": (
            "up" if revenue > previous_revenue else "down" if revenue < previous_revenue else "same"
        ),
        "revenue_change_absolute": abs(change) if change is not None else None,
        "chart": chart_days(start, today),
        "best_sellers": best_sellers,
        "payments": payments,
        "order_queue": queue,
        "active_order_count": sum(counts.values()),
        "unpaid_count": unpaid["count"],
        "unpaid_total": unpaid["total"] or Decimal("0"),
        "refund_count": refunds["count"],
        "refund_total": refunds["total"] or Decimal("0"),
        "inventory_value": stock_value,
        "ingredient_count": inventory.count(),
        "stock_alert_count": low_stock.count(),
        "out_of_stock_count": inventory.filter(quantity=0).count(),
        "stock_alerts": low_stock.order_by("quantity", "name")[:5],
        "recent_orders": Order.objects.select_related("created_by")[:6],
        "recent_activity": OrderEvent.objects.select_related("order", "user")[:5],
        "team_count": (
            User.objects.filter(
                Q(is_superuser=True)
                | Q(is_staff=True)
                | Q(groups__name__in=["Managers", "Cashiers"]),
                is_active=True,
            )
            .distinct()
            .count()
        ),
        "menu_count": Product.objects.filter(is_active=True).count(),
    }
    return render(request, "dashboard/admin_dashboard.html", context)


def report_range(request):
    today = timezone.localdate()
    try:
        start = date.fromisoformat(
            request.GET.get("start", (today - timedelta(days=6)).isoformat())
        )
        end = date.fromisoformat(request.GET.get("end", today.isoformat()))
        if end < start or (end - start).days > 366:
            raise ValueError
    except ValueError:
        messages.error(request, "Select a valid date range of up to 366 days.")
        start, end = today - timedelta(days=6), today
    return start, end


@manager_required
def reports(request):
    start, end = report_range(request)
    qs = Order.objects.filter(status="completed", paid=True, completed_at__date__range=[start, end])
    items = OrderItem.objects.filter(order__in=qs)
    cost = sum((i.unit_cost * i.quantity for i in items), Decimal("0"))
    revenue = sales_for(qs)
    tops = list(
        items.filter(parent_item__isnull=True)
        .exclude(product__is_add_on=True)
        .values("name")
        .annotate(sold=Sum("quantity"), gross_sales=Sum(F("unit_price") * F("quantity")))
        .order_by("-sold")[:8]
    )
    max_sold = max([t["sold"] for t in tops] + [1])
    for item in tops:
        item["width"] = round(item["sold"] / max_sold * 100)
    chart = chart_days(start, end) if (end - start).days <= 30 else []
    return render(
        request,
        "dashboard/reports.html",
        {
            "page": "reports",
            "start": start,
            "end": end,
            "revenue": revenue,
            "cost": cost,
            "profit": revenue - cost,
            "completed": qs.count(),
            "discount": qs.aggregate(total=Sum("discount"))["total"] or 0,
            "top_products": tops,
            "chart": chart,
            "refunds_due": Order.objects.filter(refund_due=True).count(),
            "payments": list(
                qs.values("payment_method").annotate(total=Sum("total"), count=Count("id"))
            ),
        },
    )


def csv_cell(value):
    value = str(value)
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


@manager_required
def export_csv(request, kind):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="coffee_de_luna_{kind}.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    if kind == "inventory":
        writer.writerow(
            [
                "SKU",
                "Ingredient",
                "Unit",
                "Quantity",
                "Reorder level",
                "Unit cost",
                "Stock value",
                "Active",
                "Storage",
                "Estimated stock/cost",
                "Notes",
            ]
        )
        for i in Ingredient.objects.all():
            writer.writerow(
                [
                    csv_cell(i.sku),
                    csv_cell(i.name),
                    i.unit,
                    i.quantity,
                    i.reorder_level,
                    i.cost_per_unit,
                    i.stock_value,
                    i.is_active,
                    i.get_storage_type_display(),
                    i.is_estimated,
                    csv_cell(i.notes),
                ]
            )
    elif kind == "sales":
        start, end = report_range(request)
        writer.writerow(
            [
                "Order",
                "Completed (Manila)",
                "Customer",
                "Source",
                "Payment",
                "Subtotal",
                "Discount",
                "Total",
            ]
        )
        for o in Order.objects.filter(
            status="completed", paid=True, completed_at__date__range=[start, end]
        ):
            writer.writerow(
                [
                    o.number,
                    timezone.localtime(o.completed_at).isoformat(),
                    csv_cell(o.customer_name),
                    o.source,
                    o.payment_method,
                    o.subtotal,
                    o.discount,
                    o.total,
                ]
            )
    else:
        return HttpResponse("Unknown export.", status=404)
    return response
