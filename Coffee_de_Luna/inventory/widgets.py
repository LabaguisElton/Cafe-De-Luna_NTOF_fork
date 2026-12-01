"""Inventory: widgets."""

from django import forms


class IngredientSelect(forms.Select):
    """Keep a native select as the no-script fallback for the ingredient picker."""

    def __init__(self, *args, active_only=False, **kwargs):
        attrs = dict(kwargs.pop("attrs", {}) or {})
        attrs.update(
            {
                "data-ingredient-picker": "true",
                "data-active-only": "true" if active_only else "false",
            }
        )
        super().__init__(*args, attrs=attrs, **kwargs)
