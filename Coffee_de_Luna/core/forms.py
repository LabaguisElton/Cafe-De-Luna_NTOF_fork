"""Café service: forms."""

from core.models import CafeSettings
from django import forms


class CafeSettingsForm(forms.ModelForm):
    class Meta:
        model = CafeSettings
        fields = ["accepting_orders", "service_message", "pickup_estimate_minutes"]
        widgets = {
            "service_message": forms.Textarea(attrs={"rows": 2}),
            "spotlight_note": forms.Textarea(attrs={"rows": 2}),
            "spotlight_until": forms.DateInput(attrs={"type": "date"}),
        }
        labels = {
            "spotlight": "Luna Spotlight drink",
            "spotlight_title": "Spotlight headline",
            "spotlight_note": "A note from the team",
            "spotlight_until": "Show through",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service_message"].help_text = (
            "Shown to customers. Explain a pause or share a short service update."
        )
