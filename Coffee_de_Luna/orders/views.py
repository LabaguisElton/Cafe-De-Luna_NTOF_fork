"""Orders and payments: views."""

from accounts.permissions import is_customer, is_manager, is_team, staff_required
from accounts.session import session_order_tokens
from core.http import api_errors, errors_text, private_order_response
from core.services import shop_settings
from customers.models import SavedCup
from customers.services import saved_cup_lines
from datetime import date
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count
from django.db.models import Prefetch
from django.db.models import Q
from django.http import HttpResponse
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.views.decorators.http import require_safe
from menu.barista import featured_pick
from menu.models import Category
from menu.popularity import popular_drinks
from menu.selectors import catalog, catalog_data
from orders.models import Order, OrderItem
from orders.selectors import decorate_orders, owned_orders, queue_signature, reorder_lines
from orders.services import (
    TRANSITIONS,
    change_order_status,
    create_order,
    record_payment,
    record_refund,
)
import json
import uuid


def _ordering_page(request, public=False):
    key = str(uuid.uuid4())
    keys = request.session.get("checkout_keys", [])[-9:] + [key]
    request.session["checkout_keys"] = keys
    products = list(catalog().filter(is_active=True).order_by("category__sort_order", "pk"))
    data = catalog_data(products)
    grouped = {}
    for p, item in zip(products, data):
        group_key = (p.category_id, p.menu_name or p.name, p.is_add_on)
        if group_key not in grouped:
            grouped[group_key] = {
                "name": p.menu_name or p.name,
                "category": p.category.name,
                "description": p.description,
                "badge": p.badge,
                "is_add_on": p.is_add_on,
                "variants": [],
            }
        grouped[group_key]["variants"].append(
            {
                "id": p.pk,
                "name": p.name,
                "label": p.variant_label or p.name,
                "price": p.price,
                "capacity": item["capacity"],
                "artwork": p.artwork,
                "image": item["image"],
            }
        )
    groups = list(grouped.values())
    for group in groups:
        group["variant_ids"] = ",".join(str(v["id"]) for v in group["variants"])
        group["from_price"] = min(v["price"] for v in group["variants"])
        group["selected"] = next(
            (v for v in group["variants"] if v["capacity"] > 0), group["variants"][0]
        )
        group["available"] = any(v["capacity"] > 0 for v in group["variants"])
        group["search_name"] = (
            group["name"] + " " + " ".join(v["name"] + " " + v["label"] for v in group["variants"])
        )
    drink_groups = [g for g in groups if not g["is_add_on"]]
    add_on_groups = [g for g in groups if g["is_add_on"]]
    categories = list(
        Category.objects.filter(products__is_active=True, products__is_add_on=False).distinct()
    )
    initial_category = request.GET.get("category", "")
    if initial_category not in {category.name for category in categories}:
        initial_category = "all"
    draft = request.session.pop("reorder_draft", None) if public else None
    reorder_data = None
    if draft and is_customer(request.user) and draft.get("customer_id") == request.user.pk:
        try:
            if draft.get("saved_cup_id"):
                cup = SavedCup.objects.get(pk=draft["saved_cup_id"], user=request.user)
                lines = saved_cup_lines(cup)
            else:
                order = owned_orders(request.user).get(token=draft["order_token"])
                lines = reorder_lines(order, draft.get("item_id"))
            reorder_data = {"items": lines, "draft_id": draft["draft_id"]}
            messages.info(
                request,
                "Your previous selection is in a fresh basket. Review today’s prices and confirm"
                " your order when you are ready.",
            )
        except (
            Order.DoesNotExist,
            SavedCup.DoesNotExist,
            ValidationError,
            ValueError,
            KeyError,
        ) as exc:
            messages.error(
                request,
                (
                    errors_text(exc)
                    if isinstance(exc, ValidationError)
                    else "That order could not be prepared. Please choose from the menu."
                ),
            )
    pick = featured_pick()
    request._barista_pick = pick
    barista_recipe = (
        {"id": pick.product_id, "add_ons": pick.extras} if pick and pick.available else None
    )
    barista_data = None
    if request.GET.get("barista"):
        if pick and barista_recipe and str(pick.pk) == request.GET.get("barista"):
            barista_data = barista_recipe
        else:
            messages.info(
                request,
                "The Barista Pick is unavailable right now. Explore a different cup from our menu.",
            )
    return render(
        request,
        "orders/shop.html" if public else "orders/pos.html",
        {
            "page": "pos",
            "categories": (
                Category.objects.filter(
                    products__is_active=True, products__is_add_on=False
                ).distinct()
            ),
            "products": products,
            "products_data": data,
            "drink_groups": drink_groups,
            "add_on_groups": add_on_groups,
            "checkout_key": key,
            "public": public,
            "reorder_data": reorder_data,
            "barista_data": barista_data,
            "barista_recipe": barista_recipe,
            "cart_scope": (
                f"customer_{request.user.pk}" if public and is_customer(request.user) else ""
            ),
            "initial_product": next(
                (
                    p.pk
                    for p in products
                    if not p.is_add_on and str(p.pk) == request.GET.get("drink")
                ),
                "",
            ),
            "initial_category": initial_category,
            "initial_search": request.GET.get("q", "").strip()[:80],
            "checkout_name": (
                (request.user.first_name or request.user.username)
                if is_customer(request.user)
                else ""
            ),
            **(popular_drinks(products, {p["id"]: p["capacity"] for p in data}) if public else {}),
        },
    )


def shop(request):
    return _ordering_page(request, public=True)


@staff_required
def pos(request):
    return _ordering_page(request)


@require_POST
@api_errors
def submit_order(request):
    data = json.loads(request.body)
    if not isinstance(data, dict):
        raise ValidationError("Invalid order request.")
    public = data.get("source") == "online"
    if not public and not is_team(request.user):
        return JsonResponse({"ok": False, "error": "Sign in before using the counter."}, status=403)
    key = str(data.get("submission_key", ""))
    if key not in request.session.get("checkout_keys", []):
        raise ValidationError("Your checkout expired. Reload the page and try again.")
    if public:
        if (
            not shop_settings().accepting_orders
            and not Order.objects.filter(submission_key=key).exists()
        ):
            raise ValidationError(
                "Online ordering is paused at the moment. Your basket is kept; please try again"
                " when the café reopens orders."
            )
        if len(str(data.get("customer_name", "")).strip()) < 2:
            raise ValidationError("Enter your name for pickup.")
        phone = str(data.get("phone", "")).strip()
        if len(phone) < 7 or len(phone) > 30 or not all(c.isdigit() or c in "+- ()" for c in phone):
            raise ValidationError("Enter a valid contact number.")
        previous = session_order_tokens(request)
        scope = Q(customer=request.user) if is_customer(request.user) else Q(token__in=previous)
        active = Order.objects.filter(
            scope, paid=False, status__in=["pending", "preparing", "ready"]
        )
        if active.count() >= 3 and not Order.objects.filter(submission_key=key).exists():
            raise ValidationError("Please collect your open orders before placing another one.")
    order = create_order(
        lines=data.get("items"),
        submission_key=key,
        customer=request.user if public and is_customer(request.user) else None,
        user=request.user if request.user.is_authenticated and not public else None,
        source="online" if public else "pos",
        customer_name=data.get("customer_name", ""),
        phone=data.get("phone", ""),
        order_type=data.get("order_type", "pickup" if public else "dine_in"),
        table_number=data.get("table_number", ""),
        notes=data.get("notes", ""),
        discount_percent=data.get("discount_percent", 0),
        payment_method=data.get("payment_method", "cash"),
        paid=data.get("paid") is True,
        amount_tendered=data.get("amount_tendered", 0),
    )
    if public:
        request.session["online_orders"] = list(
            dict.fromkeys(request.session.get("online_orders", []) + [str(order.token)])
        )[-30:]
    return JsonResponse(
        {
            "ok": True,
            "number": order.number,
            "redirect": (
                reverse("tracking", args=[order.token])
                if public
                else reverse("order_detail", args=[order.pk])
            ),
        }
    )


def tracking(request, token):
    order = get_object_or_404(
        Order.objects.prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.select_related("parent_item"))
        ),
        token=token,
    )
    response = render(
        request,
        "orders/tracking.html",
        {
            "order": order,
            "public": True,
            "can_keep_cup": is_customer(request.user) and order.customer_id == request.user.pk,
        },
    )
    return private_order_response(response)


@require_safe
def tracking_status(request, token):
    order = get_object_or_404(Order.objects.only("paid", "status", "refund_due"), token=token)
    return private_order_response(
        JsonResponse({"paid": order.paid, "status": order.status, "refund_due": order.refund_due})
    )


@require_safe
def customer_receipt(request, token):
    # A public receipt uses the private tracking token and confirmed payment.
    # Query strings and the customer's browser cannot mark an order as paid.
    order = get_object_or_404(
        Order.objects.filter(paid=True).prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.select_related("parent_item"))
        ),
        token=token,
    )
    return private_order_response(
        render(request, "orders/receipt.html", {"order": order, "customer_receipt": True})
    )


@staff_required
def orders(request):
    qs = Order.objects.prefetch_related("items")
    query, status = request.GET.get("q", "").strip(), request.GET.get("status", "")
    payment = request.GET.get("payment", "")
    if query:
        condition = Q(customer_name__icontains=query) | Q(phone__icontains=query)
        number = query.upper().replace("CDL-", "")
        if number.isdigit():
            condition |= Q(pk=int(number))
        qs = qs.filter(condition)
    if status in dict(Order.STATUS):
        qs = qs.filter(status=status)
    if payment == "unpaid":
        qs = qs.filter(paid=False).exclude(status="cancelled")
    elif payment == "refund":
        qs = qs.filter(refund_due=True)
    elif payment == "paid":
        qs = qs.filter(paid=True).exclude(status="cancelled")
    if request.GET.get("date"):
        try:
            qs = qs.filter(created_at__date=date.fromisoformat(request.GET["date"]))
        except ValueError:
            messages.error(request, "Choose a valid date.")
    counts = {
        row["status"]: row["count"]
        for row in Order.objects.values("status").annotate(count=Count("id"))
    }
    tabs = [
        {"value": value, "label": label, "count": counts.get(value, 0)}
        for value, label in Order.STATUS
    ]
    return render(
        request,
        "orders/orders.html",
        {
            "page": "orders",
            "orders": Paginator(qs, 15).get_page(request.GET.get("page")),
            "tabs": tabs,
            "status": status,
            "query": query,
            "payment": payment,
        },
    )


@staff_required
def order_detail(request, pk):
    order = get_object_or_404(
        Order.objects.prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.select_related("parent_item")),
            "events__user",
        ),
        pk=pk,
    )
    actions = [
        {"value": value, "label": dict(Order.STATUS)[value]}
        for value in TRANSITIONS[order.status]
        if value != "cancelled"
    ]
    return render(
        request,
        "orders/order_detail.html",
        {
            "page": "orders",
            "order": order,
            "actions": actions,
            "can_cancel": "cancelled" in TRANSITIONS[order.status],
        },
    )


@staff_required
@require_POST
def order_action(request, pk):
    get_object_or_404(Order, pk=pk)
    try:
        action = request.POST.get("action")
        if action == "payment":
            record_payment(
                pk, request.POST.get("method"), request.POST.get("amount", 0), request.user
            )
            messages.success(request, "Payment recorded.")
        elif action == "refund":
            if not is_manager(request.user):
                return HttpResponse("Manager access is required.", status=403)
            record_refund(pk, request.user)
            messages.success(request, "Manual refund recorded.")
        else:
            change_order_status(pk, action, request.user)
            messages.success(request, "Order updated.")
    except ValidationError as exc:
        messages.error(request, errors_text(exc))
    if request.POST.get("return_to") == "brew_board":
        return redirect("brew_board")
    return redirect("order_detail", pk=pk)


@staff_required
def receipt(request, pk):
    order = get_object_or_404(
        Order.objects.prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.select_related("parent_item"))
        ),
        pk=pk,
    )
    return render(request, "orders/receipt.html", {"order": order})


@staff_required
@require_safe
def brew_board(request):
    orders = list(
        Order.objects.filter(status__in=["pending", "preparing", "ready"])
        .prefetch_related("items")
        .order_by("created_at", "pk")
    )
    decorate_orders(orders)
    columns = []
    for status, label, caption in [
        ("pending", "Received", "Ready for the team"),
        ("preparing", "Brewing", "A little care in every cup"),
        ("ready", "Ready", "Waiting at the counter"),
    ]:
        matching = [o for o in orders if o.status == status]
        columns.append(
            {
                "status": status,
                "label": label,
                "caption": caption,
                "orders": matching[:30],
                "count": len(matching),
            }
        )
    return render(
        request,
        "orders/brew_board.html",
        {
            "page": "brew_board",
            "columns": columns,
            "queue_signature": queue_signature(),
            "queue_total": len(orders),
        },
    )


@staff_required
@require_safe
def brew_board_status(request):
    return private_order_response(JsonResponse({"signature": queue_signature()}))
