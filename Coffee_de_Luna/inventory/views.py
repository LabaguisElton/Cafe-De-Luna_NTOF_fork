"""Inventory: views."""

from accounts.permissions import manager_required, staff_required
from decimal import Decimal
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db import transaction
from django.db.models import F
from django.db.models import Q
from django.http import HttpResponse
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.template.loader import render_to_string
from django.views.decorators.http import require_safe
from inventory.forms import AddStockForm, AdjustmentForm, IngredientForm
from inventory.models import Ingredient, Purchase, StockMovement
from inventory.planning import restock_plan
from inventory.services import add_stock, adjust_stock


@staff_required
def inventory(request):
    qs = Ingredient.objects.all()
    query, stock = request.GET.get("q", "").strip(), request.GET.get("stock", "")
    if query:
        qs = qs.filter(Q(name__icontains=query) | Q(sku__icontains=query))
    if stock == "low":
        qs = qs.filter(quantity__lte=F("reorder_level"), is_active=True)
    elif stock == "inactive":
        qs = qs.filter(is_active=False)
    else:
        qs = qs.filter(is_active=True)
    storage = request.GET.get("storage", "")
    if storage in dict(Ingredient.STORAGE_CHOICES):
        qs = qs.filter(storage_type=storage)
    active = Ingredient.objects.filter(is_active=True)
    return render(
        request,
        "inventory/inventory.html",
        {
            "page": "inventory",
            "ingredients": Paginator(qs, 15).get_page(request.GET.get("page")),
            "ingredient_count": active.count(),
            "inventory_value": sum((i.stock_value for i in active), Decimal("0")),
            "query": query,
            "stock": stock,
            "storage": storage,
            "storage_choices": Ingredient.STORAGE_CHOICES,
            "estimated_count": active.filter(is_estimated=True).count(),
            "out_of_stock": active.filter(quantity=0).count(),
        },
    )


@manager_required
def ingredient_edit(request, pk=None):
    instance = get_object_or_404(Ingredient, pk=pk) if pk else None
    inline = pk is None and (
        request.GET.get("inline") == "1" or "application/json" in request.headers.get("Accept", "")
    )
    form = IngredientForm(
        request.POST or None, instance=instance, prefix="new_ingredient" if inline else None
    )
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                if pk:
                    # Keep the current balance and unit while editing its details.
                    locked = Ingredient.objects.select_for_update().get(pk=pk)
                    for field in form.Meta.fields:
                        if field != "opening_stock" and field != "unit":
                            setattr(locked, field, form.cleaned_data[field])
                    locked.save()
                else:
                    locked = form.save()
                    if form.cleaned_data.get("opening_stock"):
                        adjust_stock(
                            locked.pk,
                            form.cleaned_data["opening_stock"],
                            "opening",
                            request.user,
                            "Opening balance",
                        )
        except IntegrityError:
            form.add_error(
                None,
                "An ingredient with that name or SKU already exists. Choose it from the list, or"
                " use a different name and SKU.",
            )
        else:
            if inline:
                locked.refresh_from_db()
                return JsonResponse(
                    {"ok": True, "ingredient": ingredient_choice(locked)}, status=201
                )
            messages.success(request, "Ingredient saved.")
            return redirect("inventory")
    if inline:
        html = render_to_string(
            "inventory/partials/ingredient_create_form.html", {"form": form}, request=request
        )
        if request.method == "POST":
            return JsonResponse({"ok": False, "html": html}, status=400)
        return HttpResponse(html)
    return render(
        request,
        "core/form.html",
        {
            "page": "inventory",
            "form": form,
            "title": "Edit ingredient" if pk else "New ingredient",
            "subtitle": "Keep every gram, milliliter, and piece accounted for.",
            "back": "inventory",
        },
    )


def ingredient_choice(ingredient):
    return {
        "id": ingredient.pk,
        "name": ingredient.name,
        "label": str(ingredient),
        "sku": ingredient.sku,
        "unit": ingredient.unit,
        "unit_label": ingredient.get_unit_display(),
        "storage": ingredient.storage_type,
        "storage_label": ingredient.get_storage_type_display(),
        "quantity": str(ingredient.quantity),
        "low_stock": ingredient.low_stock,
        "active": ingredient.is_active,
    }


@staff_required
@require_safe
def ingredient_choices(request):
    response = JsonResponse(
        {"ingredients": [ingredient_choice(i) for i in Ingredient.objects.order_by("name")]}
    )
    response["Cache-Control"] = "private, no-store"
    return response


@manager_required
def adjustment(request):
    form = AdjustmentForm(
        request.POST or None,
        initial={
            "ingredient": request.GET.get("ingredient"),
            "quantity": request.GET.get("quantity", ""),
        },
    )
    if request.method == "POST" and form.is_valid():
        try:
            d = form.cleaned_data
            adjust_stock(d["ingredient"].pk, d["quantity"], d["kind"], request.user, d["reason"])
            messages.success(request, "Stock updated and recorded in the movement history.")
            return redirect("inventory")
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(
        request,
        "core/form.html",
        {
            "page": "inventory",
            "form": form,
            "title": "Adjust stock",
            "subtitle": "Record a count correction or ingredients lost to waste.",
            "back": "inventory",
        },
    )


@staff_required
def movements(request):
    qs = StockMovement.objects.select_related("ingredient", "user", "order")
    if request.GET.get("ingredient", "").isdigit():
        qs = qs.filter(ingredient_id=int(request.GET["ingredient"]))
    if request.GET.get("kind") in dict(StockMovement.KIND):
        qs = qs.filter(kind=request.GET["kind"])
    return render(
        request,
        "inventory/movements.html",
        {
            "page": "inventory",
            "movements": Paginator(qs, 25).get_page(request.GET.get("page")),
            "ingredients": Ingredient.objects.all(),
            "kinds": StockMovement.KIND,
        },
    )


@manager_required
def stock_receipts(request):
    qs = Purchase.objects.select_related("ingredient", "received_by")
    return render(
        request,
        "inventory/stock_receipts.html",
        {"page": "stock", "receipts": Paginator(qs, 20).get_page(request.GET.get("page"))},
    )


@manager_required
def stock_add(request):
    form = AddStockForm(
        request.POST or None,
        initial={
            "ingredient": request.GET.get("ingredient"),
            "quantity": request.GET.get("quantity", ""),
        },
    )
    if request.method == "POST" and form.is_valid():
        try:
            add_stock(form.save(commit=False), request.user)
            messages.success(
                request, "Stock added. The inventory balance and movement history are updated."
            )
            return redirect("stock_receipts")
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(
        request,
        "core/form.html",
        {
            "page": "stock",
            "form": form,
            "title": "Add supply stock",
            "subtitle": (
                "Choose an ingredient and enter the quantity to add. Cost and notes are optional."
            ),
            "back": "stock_receipts",
            "submit_label": "Add stock",
        },
    )


@manager_required
@require_safe
def pantry_planner(request):
    days = int(request.GET.get("days")) if request.GET.get("days") in ["3", "7", "14"] else 7
    rows = restock_plan(days)
    needed = [r for r in rows if r["suggested"] > 0]
    return render(
        request,
        "inventory/pantry_planner.html",
        {
            "page": "pantry",
            "rows": rows,
            "days": str(days),
            "restock_count": len(needed),
            "estimated_cost": sum(r["estimated_cost"] for r in needed),
        },
    )
