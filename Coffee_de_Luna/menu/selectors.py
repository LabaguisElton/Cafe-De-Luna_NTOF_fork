"""Menu and recipes: selectors."""

from menu.customizations import drink_capacity, extra_label
from menu.models import Product


def catalog():
    return Product.objects.select_related("category").prefetch_related("recipe_items__ingredient")


def catalog_data(products):
    milk_choices = [p for p in products if p.is_add_on and p.customization_type == "milk"]
    data = []
    for p in products:
        milk_options = {}
        if not p.is_add_on:
            for addon in milk_choices:
                replacing = any(
                    r.ingredient_id == addon.replaces_ingredient_id for r in p.recipe_items.all()
                )
                milk_options[str(addon.pk)] = {
                    "mode": "replace" if replacing else "extra",
                    "label": extra_label(addon) if replacing else "Add " + extra_label(addon),
                    "capacity": drink_capacity(p, [(addon, 1)]),
                }
        bits = [bit.strip() for bit in p.variant_label.split("·") if bit.strip()]
        option = (
            bits[0] if len(bits) > 2 or (len(bits) == 2 and p.category.name == "Fruit Tea") else ""
        )
        serving = " · ".join(bits[1:] if option else bits) or p.variant_label or "House serving"
        default_capacity = p.capacity
        data.append(
            {
                "id": p.pk,
                "name": p.name,
                "menu_name": p.menu_name or p.name,
                "category": p.category.name,
                "price": str(p.price),
                "variant_label": p.variant_label,
                "serving": serving,
                "option": option,
                "option_title": "Included topping" if p.category.name == "Fruit Tea" else "Flavour",
                "description": p.description,
                "artwork": p.artwork,
                "badge": p.badge,
                "image": p.image.url if p.image else "",
                "default_capacity": default_capacity,
                "capacity": max(
                    [default_capacity] + [m["capacity"] for m in milk_options.values()]
                ),
                "is_add_on": p.is_add_on,
                "customization_type": p.customization_type,
                "max_per_drink": p.max_per_drink,
                "extra_label": extra_label(p) if p.is_add_on else "",
                "milk_options": milk_options,
            }
        )
    return data
