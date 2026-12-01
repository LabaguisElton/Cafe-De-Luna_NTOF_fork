"""Customer experience: forms."""

from customers.models import DrinkReview, SavedCup, TasteProfile
from django import forms
from menu.models import Category


class TasteProfileForm(forms.ModelForm):
    class Meta:
        model = TasteProfile
        fields = ["mood", "favourite_category"]
        labels = {"mood": "My coffee mood", "favourite_category": "A collection I love"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["favourite_category"].queryset = Category.objects.filter(
            products__is_active=True, products__is_add_on=False
        ).distinct()
        self.fields["favourite_category"].empty_label = "Keep exploring"


class SavedCupForm(forms.ModelForm):
    class Meta:
        model = SavedCup
        fields = ["name"]
        labels = {"name": "Give this usual a name"}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "My Monday pick", "autocomplete": "off"})
        }


class DrinkReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(
        coerce=int,
        choices=[
            (5, "5 · Loved it"),
            (4, "4 · Really good"),
            (3, "3 · It was okay"),
            (2, "2 · Could be better"),
            (1, "1 · Not for me"),
        ],
    )

    class Meta:
        model = DrinkReview
        fields = ["rating", "note", "share_with_team"]
        labels = {
            "note": "My tasting note",
            "share_with_team": "Share this rating and note with the café team",
        }
        widgets = {
            "note": forms.Textarea(attrs={"rows": 3, "placeholder": "What made this cup yours?"})
        }
