"""Menu and recipes records. Existing table names preserve database upgrades."""

import uuid
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from core.constants import ZERO


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "cafe_category"
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


class Product(models.Model):
    CUSTOMIZATIONS = [
        ("extra", "Other extra"),
        ("espresso", "Extra espresso"),
        ("syrup", "Syrup flavour"),
        ("milk", "Milk choice"),
        ("whip", "Whipped cream"),
        ("sea_salt", "Sea salt cream"),
    ]
    ART_CHOICES = [
        ("latte", "Latte"),
        ("iced", "Iced coffee"),
        ("espresso", "Espresso"),
        ("matcha", "Matcha"),
        ("chocolate", "Chocolate"),
        ("croissant", "Croissant"),
        ("cake", "Cake"),
        ("frappe", "Frappé"),
        ("fruit_tea", "Fruit tea"),
    ]
    name = models.CharField(max_length=100, unique=True)
    menu_name = models.CharField(
        max_length=80, blank=True, help_text="Optional shared name for size or flavour choices."
    )
    variant_label = models.CharField(
        max_length=80, blank=True, help_text="For example: Hot · 8oz or Caramel · Iced · 16oz."
    )
    menu_key = models.CharField(max_length=80, unique=True, null=True, blank=True, editable=False)
    is_add_on = models.BooleanField(default=False, verbose_name="Add-on item")
    customization_type = models.CharField(max_length=12, choices=CUSTOMIZATIONS, default="extra")
    max_per_drink = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1), MaxValueValidator(3)]
    )
    replaces_ingredient = models.ForeignKey(
        "inventory.Ingredient",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="milk_alternatives",
        help_text=(
            "For a milk choice only: replace this ingredient with the same amount of the add-on’s"
            " single recipe ingredient. Otherwise add the normal portion."
        ),
    )
    recipe_is_estimated = models.BooleanField(
        default=False, verbose_name="Recipe quantities are estimates"
    )
    recipe_notes = models.CharField(max_length=250, blank=True)
    category = models.ForeignKey("menu.Category", on_delete=models.PROTECT, related_name="products")
    description = models.CharField(max_length=240, blank=True)
    price = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    image = models.ImageField(upload_to="menu/", blank=True)
    artwork = models.CharField(max_length=20, choices=ART_CHOICES, default="latte")
    badge = models.CharField(max_length=25, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "cafe_product"
        ordering = ["category__sort_order", "name"]
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gt=0), name="positive_price")
        ]

    @property
    def capacity(self):
        recipes = list(self.recipe_items.all())
        if not self.is_active or not recipes or any(not r.ingredient.is_active for r in recipes):
            return 0
        return min(int(r.ingredient.quantity // r.quantity) for r in recipes)

    @property
    def recipe_cost(self):
        return sum((r.quantity * r.ingredient.cost_per_unit for r in self.recipe_items.all()), ZERO)

    def __str__(self):
        return self.name


class RecipeItem(models.Model):
    product = models.ForeignKey(
        "menu.Product", related_name="recipe_items", on_delete=models.CASCADE
    )
    ingredient = models.ForeignKey("inventory.Ingredient", on_delete=models.PROTECT)
    quantity = models.DecimalField(
        max_digits=12, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )

    class Meta:
        db_table = "cafe_recipeitem"
        constraints = [
            models.UniqueConstraint(
                fields=["product", "ingredient"], name="unique_recipe_ingredient"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="positive_recipe_quantity"
            ),
        ]

    def __str__(self):
        return f"{self.product}: {self.quantity} {self.ingredient.unit} {self.ingredient.name}"


class BaristaPick(models.Model):
    """A single staff-curated recipe. Menu prices and stock always stay live."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    product = models.ForeignKey("menu.Product", null=True, on_delete=models.SET_NULL)
    title = models.CharField(max_length=60)
    note = models.CharField(max_length=200, blank=True)
    byline = models.CharField(max_length=50, blank=True)
    extras = models.JSONField(default=list, blank=True)
    image = models.ImageField(upload_to="barista/", blank=True)
    is_active = models.BooleanField(default=True, verbose_name="Show on the customer menu")
    show_until = models.DateField(null=True, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cafe_baristapick"
        constraints = [models.CheckConstraint(condition=models.Q(pk=1), name="one_barista_pick")]
