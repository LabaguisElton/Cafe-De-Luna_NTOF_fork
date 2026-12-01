"""Menu and recipes: forms."""

from django import forms
from django.core.exceptions import ValidationError
from django.forms import BaseInlineFormSet
from django.forms import inlineformset_factory
from inventory.widgets import IngredientSelect
from menu.barista import recipe_choices
from menu.models import BaristaPick, Category, Product, RecipeItem


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "menu_name",
            "variant_label",
            "category",
            "description",
            "price",
            "artwork",
            "image",
            "badge",
            "is_add_on",
            "customization_type",
            "max_per_drink",
            "replaces_ingredient",
            "recipe_is_estimated",
            "recipe_notes",
            "is_active",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 2}),
            "recipe_notes": forms.Textarea(attrs={"rows": 2}),
            "replaces_ingredient": IngredientSelect(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["customization_type"].required = False
        self.fields["max_per_drink"].required = False
        self.fields["category"].label = "Menu group"
        self.fields["category"].help_text = (
            "The section where this item appears, such as Coffee or Fruit Tea."
        )
        self.fields["customization_type"].help_text = (
            "Used only for add-ons. Customers choose these inside their drink’s Customize screen."
        )
        self.fields["max_per_drink"].help_text = (
            "1–3 extra portions per drink. Milk and cream choices always allow one."
        )

    def clean(self):
        data = super().clean()
        data["customization_type"] = (
            data.get("customization_type") or self.instance.customization_type or "extra"
        )
        data["max_per_drink"] = data.get("max_per_drink") or self.instance.max_per_drink or 1
        if data.get("replaces_ingredient") and (
            not data.get("is_add_on") or data["customization_type"] != "milk"
        ):
            self.add_error("replaces_ingredient", "Only a milk add-on can replace an ingredient.")
        return data

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and hasattr(image, "size") and image.size > 4 * 1024 * 1024:
            raise forms.ValidationError("Choose an image smaller than 4 MB.")
        return image


class RecipeSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        rows = [f for f in self.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]
        if not rows:
            raise forms.ValidationError(
                "Add at least one ingredient so inventory can track this menu item."
            )
        if self.instance.replaces_ingredient_id:
            replacement = self.instance.replaces_ingredient
            if (
                len(rows) != 1
                or rows[0].cleaned_data["ingredient"].pk == replacement.pk
                or rows[0].cleaned_data["ingredient"].unit != replacement.unit
            ):
                raise forms.ValidationError(
                    "A milk replacement needs exactly one different ingredient in the same unit as"
                    " the milk it replaces."
                )


class RecipeItemForm(forms.ModelForm):
    class Meta:
        model = RecipeItem
        fields = ["ingredient", "quantity"]
        widgets = {"ingredient": IngredientSelect()}


RecipeFormSet = inlineformset_factory(
    Product,
    RecipeItem,
    form=RecipeItemForm,
    formset=RecipeSet,
    fields=["ingredient", "quantity"],
    extra=1,
    can_delete=True,
)


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "sort_order"]
        labels = {"name": "Menu group name", "sort_order": "Display order"}
        help_texts = {
            "name": "A drink section such as Coffee, Non-coffee, or Fruit Tea.",
            "sort_order": "Lower numbers appear first on the menu.",
        }


class BaristaPickForm(forms.ModelForm):
    revision = forms.CharField(required=False, widget=forms.HiddenInput)
    extras = forms.JSONField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = BaristaPick
        fields = [
            "title",
            "product",
            "extras",
            "note",
            "byline",
            "image",
            "show_until",
            "is_active",
        ]
        labels = {
            "title": "Name your pick",
            "product": "Choose the drink & serving",
            "note": "A note for our guests",
            "byline": "Picked by",
            "image": "Your drink photo",
            "show_until": "Feature through",
        }
        widgets = {
            "note": forms.Textarea(
                attrs={"rows": 3, "placeholder": "What makes this cup worth a try?"}
            ),
            "title": forms.TextInput(attrs={"placeholder": "e.g. A little moonlit indulgence"}),
            "byline": forms.TextInput(attrs={"placeholder": "e.g. Barista Bea"}),
            "show_until": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = (
            Product.objects.filter(is_active=True, is_add_on=False)
            .select_related("category")
            .prefetch_related("recipe_items__ingredient")
        )
        self.fields["product"].empty_label = "Select a house drink"
        grouped = {}
        for product in self.fields["product"].queryset:
            grouped.setdefault(product.category.name, []).append((product.pk, product.name))
        self.fields["product"].choices = [("", "Select a house drink")] + list(grouped.items())
        self.fields["image"].help_text = (
            "Optional JPEG, PNG, or WebP, up to 5 MB. The drink illustration is used when blank."
        )
        self.fields["show_until"].help_text = (
            "Optional last day. Leave blank to keep this pick featured."
        )
        self.initial["revision"] = (
            self.instance.updated_at.isoformat() if self.instance.updated_at else ""
        )

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and hasattr(image, "content_type"):
            if image.size > 5 * 1024 * 1024 or image.content_type not in [
                "image/jpeg",
                "image/png",
                "image/webp",
            ]:
                raise forms.ValidationError("Choose a JPEG, PNG, or WebP image up to 5 MB.")
            if getattr(image, "image", None) and image.image.format not in ["JPEG", "PNG", "WEBP"]:
                raise forms.ValidationError("Choose a JPEG, PNG, or WebP image.")
        return image

    def clean(self):
        data = super().clean()
        product = data.get("product")
        rows = data.get("extras") or []
        if product and "extras" not in self.errors:
            try:
                recipe_choices(product, rows)
                data["extras"] = sorted(rows, key=lambda row: row["id"])
            except ValidationError as exc:
                self.add_error("extras", exc)
        return data
