"""Inventory: forms."""

from django import forms
from inventory.models import Ingredient, Purchase
from inventory.widgets import IngredientSelect


class IngredientForm(forms.ModelForm):
    opening_stock = forms.DecimalField(
        max_digits=13,
        decimal_places=3,
        min_value=0,
        initial=0,
        required=False,
        help_text=(
            "Starting quantity in g, ml, or pcs. To restock this ingredient later, use Add stock."
        ),
    )

    class Meta:
        model = Ingredient
        fields = [
            "name",
            "sku",
            "unit",
            "storage_type",
            "opening_stock",
            "reorder_level",
            "cost_per_unit",
            "notes",
            "is_estimated",
            "is_active",
        ]
        widgets = {"notes": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["storage_type"].required = False
        if self.instance.pk:
            self.fields.pop("opening_stock")
            self.fields["unit"].disabled = True
        self.fields["cost_per_unit"].help_text = (
            "Cost per gram, milliliter, or piece. Deliveries update the weighted average."
        )

    def clean_storage_type(self):
        return self.cleaned_data.get("storage_type") or self.instance.storage_type or "unspecified"


class AddStockForm(forms.ModelForm):
    unit_cost = forms.DecimalField(
        max_digits=12,
        decimal_places=4,
        min_value=0,
        required=False,
        label="Cost per unit",
        help_text=(
            "Optional. Leave blank to use the ingredient’s current average cost per g, ml, or"
            " piece."
        ),
    )

    class Meta:
        model = Purchase
        fields = ["ingredient", "quantity", "unit_cost", "notes"]
        labels = {"quantity": "Quantity to add"}
        widgets = {"notes": forms.Textarea(attrs={"rows": 2, "placeholder": "Optional stock note"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ingredient"].widget = IngredientSelect(active_only=True)
        self.fields["ingredient"].queryset = Ingredient.objects.filter(is_active=True)
        self.fields["quantity"].help_text = (
            "Enter a positive amount in the selected ingredient’s unit: g, ml, or pcs. Example: 1"
            " kg = 1,000 g."
        )


class AdjustmentForm(forms.Form):
    ingredient = forms.ModelChoiceField(
        queryset=Ingredient.objects.all(), widget=IngredientSelect()
    )
    kind = forms.ChoiceField(
        choices=[("adjust", "Stock correction"), ("waste", "Waste / spoilage")]
    )
    quantity = forms.DecimalField(
        max_digits=13,
        decimal_places=3,
        help_text="Signed change in base units. Use -100 to remove 100; use 100 to add 100.",
    )
    reason = forms.CharField(max_length=250, widget=forms.Textarea(attrs={"rows": 3}))

    def clean(self):
        data = super().clean()
        qty = data.get("quantity", 0)
        if not qty:
            self.add_error("quantity", "Enter a non-zero quantity.")
        if data.get("kind") == "waste" and qty > 0:
            self.add_error("quantity", "Use a negative quantity to record waste.")
        return data
