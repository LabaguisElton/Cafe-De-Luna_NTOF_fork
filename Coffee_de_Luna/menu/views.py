"""Menu and recipes: views."""

from accounts.permissions import manager_required, staff_required
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from menu.forms import BaristaPickForm, CategoryForm, ProductForm, RecipeFormSet
from menu.models import BaristaPick, Category, Product
from menu.selectors import catalog, catalog_data


@staff_required
def menu(request):
    products = catalog()
    if request.GET.get("q"):
        products = products.filter(name__icontains=request.GET["q"])
    return render(
        request,
        "menu/menu.html",
        {"page": "menu", "products": products, "categories": Category.objects.all()},
    )


@manager_required
def product_edit(request, pk=None):
    with transaction.atomic():
        instance = (
            get_object_or_404(Product.objects.select_for_update(), pk=pk) if pk else Product()
        )
        form = ProductForm(request.POST or None, request.FILES or None, instance=instance)
        formset = RecipeFormSet(request.POST or None, instance=instance, prefix="recipe")
        if request.method == "POST" and form.is_valid() and formset.is_valid():
            form.save()
            formset.save()
            messages.success(request, "Menu item and recipe saved.")
            return redirect("menu")
    return render(
        request,
        "menu/product_form.html",
        {
            "page": "menu",
            "form": form,
            "formset": formset,
            "title": "Edit menu item" if pk else "New menu item",
        },
    )


@manager_required
def category_add(request):
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Menu group added.")
        return redirect("menu")
    return render(
        request,
        "core/form.html",
        {
            "page": "menu",
            "form": form,
            "title": "New menu group",
            "subtitle": (
                "Create a drink section such as Coffee or Fruit Tea. New ingredients are created"
                " separately in Inventory."
            ),
            "back": "menu",
        },
    )


@staff_required
def barista_pick_edit(request):
    pick = BaristaPick.objects.filter(pk=1).first() or BaristaPick()
    form = BaristaPickForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=pick,
        initial={"byline": pick.byline or request.user.first_name or "The Luna baristas"},
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            locked = BaristaPick.objects.select_for_update().filter(pk=1).first()
            current_revision = locked.updated_at.isoformat() if locked else ""
            if form.cleaned_data["revision"] != current_revision:
                form.add_error(
                    None,
                    "Another team member updated the pick. Reload this page before saving your"
                    " changes.",
                )
            else:
                locked = locked or BaristaPick()
                for field in form.Meta.fields:
                    setattr(locked, field, getattr(form.instance, field))
                locked.updated_by = request.user
                locked.full_clean()
                locked.save()
                messages.success(
                    request,
                    "Barista Pick saved. Your featured recipe is updated on the customer menu.",
                )
                return redirect("barista_pick_edit")
    products = list(catalog().filter(is_active=True))
    return render(
        request,
        "menu/barista_pick_edit.html",
        {
            "page": "barista_pick",
            "form": form,
            "pick": pick,
            "products_data": catalog_data(products),
        },
    )
