"""Customer experience: views."""

from accounts.permissions import customer_required, is_customer, staff_required
from accounts.session import session_order_tokens
from core.http import errors_text, private_order_response
from customers.forms import DrinkReviewForm, SavedCupForm, TasteProfileForm
from customers.models import DrinkReview, SavedCup, TasteProfile
from customers.services import (
    coffee_journey,
    moonlight_picks,
    prepare_shelf,
    saved_cup_lines,
    snapshot_configuration,
)
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count
from django.db.models import Prefetch
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.decorators.http import require_safe
from menu.models import Category
from menu.popularity import popular_drinks
from orders.models import Order, OrderItem
from orders.selectors import decorate_orders, owned_orders, recent_drinks, reorder_lines
import uuid


def my_orders(request):
    if is_customer(request.user):
        scope = Q(customer=request.user)
    else:
        scope = Q(customer__isnull=True, token__in=session_order_tokens(request))
    orders = Order.objects.filter(scope).prefetch_related(
        Prefetch("items", queryset=OrderItem.objects.select_related("product", "parent_item"))
    )
    totals = orders.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(status__in=["pending", "preparing", "ready"])),
        receipts=Count("id", filter=Q(paid=True)),
    )
    payment = request.GET.get("payment", "")
    if payment == "paid":
        orders = orders.filter(paid=True)
    elif payment == "unpaid":
        orders = orders.filter(paid=False).exclude(status="cancelled")
    query, status = request.GET.get("q", "").strip()[:100], request.GET.get("status", "")
    if query:
        condition = Q(items__name__icontains=query)
        number = query.upper().replace("CDL-", "")
        if number.isdecimal():
            condition |= Q(pk=int(number))
        orders = orders.filter(condition).distinct()
    if status == "active":
        orders = orders.filter(status__in=["pending", "preparing", "ready"])
    elif status in dict(Order.STATUS):
        orders = orders.filter(status=status)
    else:
        status = ""
    page = Paginator(orders, 10).get_page(request.GET.get("page"))
    page.object_list = decorate_orders(list(page.object_list))
    response = render(
        request,
        "orders/my_orders.html",
        {
            "orders": page,
            "order_totals": totals,
            "payment": payment,
            "query": query,
            "status": status,
            "status_choices": Order.STATUS,
            "customer_page": "orders",
            "registered_customer": is_customer(request.user),
        },
    )
    return private_order_response(response)


@customer_required
def customer_dashboard(request):
    orders = owned_orders(request.user)
    totals = orders.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(status__in=["pending", "preparing", "ready"])),
        receipts=Count("id", filter=Q(paid=True)),
    )
    active = decorate_orders(list(orders.filter(status__in=["pending", "preparing", "ready"])[:3]))
    for order in active:
        order.progress = {"pending": 1, "preparing": 2, "ready": 3}[order.status]
    hour = timezone.localtime().hour
    greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    name = request.user.first_name or "coffee lover"
    collections = list(
        Category.objects.filter(products__is_active=True, products__is_add_on=False).distinct()
    )
    if len(collections) > 4:
        collections = collections[:3] + collections[-1:]
    artwork = {
        "Coffee": "iced",
        "Non-coffee": "matcha",
        "Frappé Coffee": "frappe",
        "Frappé Non-coffee": "chocolate",
        "Fruit Tea": "fruit_tea",
    }
    for collection in collections:
        collection.artwork = artwork.get(collection.name, "latte")
    return private_order_response(
        render(
            request,
            "customers/customer_dashboard.html",
            {
                "customer_page": "home",
                "greeting": greeting,
                "customer_name": name,
                "order_totals": totals,
                "active_orders": active,
                "recent_orders": decorate_orders(list(orders[:2])),
                "recent_drinks": recent_drinks(request.user),
                "collections": collections,
                "journey": coffee_journey(request.user),
                "moonlight_picks": moonlight_picks(request.user),
                "saved_count": request.user.saved_cups.count(),
                "journal_count": request.user.drink_reviews.count(),
                **popular_drinks(),
            },
        )
    )


@customer_required
@require_POST
def reorder(request, token):
    order = get_object_or_404(owned_orders(request.user), token=token)
    item_id = None
    try:
        if request.POST.get("item"):
            item_id = int(request.POST["item"])
        reorder_lines(order, item_id)
    except (ValidationError, ValueError) as exc:
        messages.error(
            request,
            (
                errors_text(exc)
                if isinstance(exc, ValidationError)
                else "Please choose a valid drink from your order."
            ),
        )
        return redirect("customer_dashboard")
    request.session["reorder_draft"] = {
        "customer_id": request.user.pk,
        "order_token": str(order.token),
        "item_id": item_id,
        "draft_id": str(uuid.uuid4()),
    }
    return redirect(reverse("shop") + "#menu")


def owned_drink(user, pk):
    return get_object_or_404(
        OrderItem.objects.select_related("order", "product").prefetch_related("add_ons"),
        pk=pk,
        order__customer=user,
        parent_item__isnull=True,
    )


@customer_required
@require_safe
def coffee_shelf(request):
    cups = Paginator(
        SavedCup.objects.filter(user=request.user).select_related("product"), 12
    ).get_page(request.GET.get("page"))
    prepare_shelf(cups.object_list)
    profile = TasteProfile.objects.filter(user=request.user).first() or TasteProfile(
        user=request.user
    )
    return private_order_response(
        render(
            request,
            "customers/coffee_shelf.html",
            {
                "customer_page": "shelf",
                "cups": cups,
                "taste_form": TasteProfileForm(instance=profile),
                "journey": coffee_journey(request.user),
            },
        )
    )


@customer_required
def save_cup(request, pk):
    item = owned_drink(request.user, pk)
    config = snapshot_configuration(item)
    existing = SavedCup.objects.filter(user=request.user, fingerprint=config["fingerprint"]).first()
    form = SavedCupForm(
        request.POST if request.method == "POST" else None,
        initial={
            "name": (
                existing.name
                if existing
                else (item.product.menu_name if item.product else item.name)[:60]
            )
        },
    )
    if request.method == "POST" and form.is_valid():
        # A double-click updates the same configuration instead of duplicating it.
        SavedCup.objects.update_or_create(
            user=request.user,
            fingerprint=config["fingerprint"],
            defaults={**config, "name": form.cleaned_data["name"]},
        )
        messages.success(request, "Your usual is saved to your coffee shelf.")
        return redirect("coffee_shelf")
    return private_order_response(
        render(
            request,
            "customers/ritual_form.html",
            {
                "form": form,
                "item": item,
                "title": "Keep this cup close.",
                "subtitle": "Save this exact drink and its extras for your next coffee moment.",
                "button_label": "Save my usual",
                "customer_page": "shelf",
                "form_kind": "save",
            },
        )
    )


@customer_required
@require_POST
def saved_cup_action(request, pk):
    cup = get_object_or_404(SavedCup, pk=pk, user=request.user)
    action = request.POST.get("action")
    if action == "remove":
        cup.delete()
        messages.success(request, "Usual removed from your shelf.")
    elif action == "rename":
        form = SavedCupForm(request.POST, instance=cup)
        if form.is_valid():
            form.save()
            messages.success(request, "Your usual has a new name.")
        else:
            messages.error(request, "Choose a name between 1 and 60 characters.")
    elif action == "order":
        try:
            saved_cup_lines(cup)
            request.session["reorder_draft"] = {
                "customer_id": request.user.pk,
                "saved_cup_id": cup.pk,
                "draft_id": str(uuid.uuid4()),
            }
            return redirect(reverse("shop") + "#menu")
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
    else:
        messages.error(request, "Choose an action for this saved cup.")
    return redirect("coffee_shelf")


@customer_required
@require_POST
def taste_preferences(request):
    with transaction.atomic():
        profile, _ = TasteProfile.objects.select_for_update().get_or_create(user=request.user)
        form = TasteProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Your Moonlight Picks now follow your coffee mood.")
            return redirect("customer_dashboard")
    return private_order_response(
        render(
            request,
            "customers/ritual_form.html",
            {
                "form": form,
                "title": "Your cup, your mood.",
                "subtitle": "Choose what you would like to explore.",
                "button_label": "Save preferences",
                "customer_page": "shelf",
            },
        )
    )


@customer_required
@require_safe
def brew_journal(request):
    notes = DrinkReview.objects.filter(user=request.user).select_related(
        "order_item__product", "order_item__order"
    )
    return private_order_response(
        render(
            request,
            "customers/brew_journal.html",
            {
                "customer_page": "journal",
                "notes": Paginator(notes, 10).get_page(request.GET.get("page")),
            },
        )
    )


@customer_required
def review_drink(request, pk):
    item = owned_drink(request.user, pk)
    if not item.order.paid or item.order.status != "completed":
        messages.info(request, "You can add a tasting note once this order is paid and completed.")
        return redirect("my_orders")
    note = DrinkReview.objects.filter(user=request.user, order_item=item).first()
    form = DrinkReviewForm(request.POST if request.method == "POST" else None, instance=note)
    if request.method == "POST" and form.is_valid():
        # Recheck under the order lock, consistent with payment/status services.
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=item.order_id)
            if not order.paid or order.status != "completed":
                return redirect("my_orders")
            DrinkReview.objects.update_or_create(
                order_item=item, user=request.user, defaults=form.cleaned_data
            )
        messages.success(request, "Your tasting note is kept in your Brew Journal.")
        return redirect("brew_journal")
    return private_order_response(
        render(
            request,
            "customers/ritual_form.html",
            {
                "form": form,
                "item": item,
                "title": "How was your coffee moment?",
                "subtitle": (
                    "Remember the flavours you love. Your note stays private unless you choose to"
                    " share it."
                ),
                "button_label": "Save tasting note",
                "customer_page": "journal",
                "form_kind": "review",
            },
        )
    )


@customer_required
@require_POST
def delete_review(request, pk):
    note = get_object_or_404(DrinkReview, pk=pk, user=request.user)
    note.delete()
    messages.success(request, "Tasting note removed.")
    return redirect("brew_journal")


@staff_required
@require_safe
def coffee_feedback(request):
    # Never expose private journal notes, even to an administrator.
    notes = DrinkReview.objects.filter(share_with_team=True).select_related(
        "order_item__order", "user"
    )
    return render(
        request,
        "customers/coffee_feedback.html",
        {"page": "feedback", "notes": Paginator(notes, 15).get_page(request.GET.get("page"))},
    )
