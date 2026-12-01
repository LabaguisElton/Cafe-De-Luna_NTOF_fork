"""Accounts and access: forms."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User


def clean_customer_username(value, user=None):
    value = value.strip()
    # Keep an existing identifier usable until its owner chooses a new username.
    if user and value == user.username:
        return value
    import re

    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", value):
        raise forms.ValidationError("Use 3–30 letters, numbers, dots, underscores, or hyphens.")
    value = value.lower()
    matches = User.objects.filter(username__iexact=value)
    if user:
        matches = matches.exclude(pk=user.pk)
    if matches.exists():
        raise forms.ValidationError("That username is already taken. Choose another one.")
    return value


class LoginForm(AuthenticationForm):
    """One username/password form for customer, café team and administrator accounts."""

    username = forms.CharField(
        label="Username",
        max_length=150,
        widget=forms.TextInput(
            attrs={
                "autocomplete": "username",
                "autocapitalize": "none",
                "spellcheck": "false",
                "placeholder": "Your username",
            }
        ),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={"autocomplete": "current-password", "placeholder": "Your password"}
        )
    )

    def clean_username(self):
        value = self.cleaned_data["username"].strip()
        if User.objects.filter(username=value).exists():
            return value
        matches = list(
            User.objects.filter(username__iexact=value).values_list("username", flat=True)[:2]
        )
        return matches[0] if len(matches) == 1 else value


class CustomerRegistrationForm(UserCreationForm):
    username = forms.CharField(
        max_length=30,
        label="Username",
        help_text="3–30 letters, numbers, dots, underscores, or hyphens.",
        widget=forms.TextInput(
            attrs={
                "autocomplete": "username",
                "autocapitalize": "none",
                "spellcheck": "false",
                "placeholder": "e.g. moonlit.cup",
            }
        ),
    )
    preferred_name = forms.CharField(
        max_length=50,
        label="What should we call you?",
        widget=forms.TextInput(
            attrs={"autocomplete": "nickname", "placeholder": "Your name or nickname"}
        ),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["preferred_name", "username"]

    def clean_username(self):
        return clean_customer_username(self.cleaned_data["username"])

    def _post_clean(self):
        self.instance.first_name = self.cleaned_data.get("preferred_name", "")
        super()._post_clean()

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data["preferred_name"]
        user.last_name = ""
        user.email = ""
        if commit:
            user.save()
        return user


class CustomerProfileForm(forms.ModelForm):
    preferred_name = forms.CharField(
        max_length=50,
        label="What should we call you?",
        widget=forms.TextInput(attrs={"autocomplete": "nickname"}),
    )
    current_password = forms.CharField(
        required=False,
        label="Current password",
        help_text="Required only when changing your username.",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    class Meta:
        model = User
        fields = ["preferred_name", "username"]
        widgets = {
            "username": forms.TextInput(
                attrs={"autocomplete": "username", "autocapitalize": "none", "spellcheck": "false"}
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["preferred_name"] = (
            self.instance.first_name or self.instance.username.split("@")[0]
        )
        self.fields["username"].help_text = (
            "Use 3–30 letters, numbers, dots, underscores, or hyphens for a new username."
        )

    def clean_username(self):
        return clean_customer_username(self.cleaned_data["username"], self.instance)

    def clean(self):
        data = super().clean()
        if data.get("username") and data["username"] != self.instance.username:
            if not self.instance.check_password(data.get("current_password") or ""):
                self.add_error(
                    "current_password", "Enter your current password to change your username."
                )
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data["preferred_name"]
        if commit:
            user.save(update_fields=["username", "first_name"])
        return user


class StaffForm(UserCreationForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)
    role = forms.ChoiceField(choices=[("cashier", "Cashier"), ("manager", "Manager")])

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username", "first_name", "last_name", "email", "role"]

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if email and User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email
