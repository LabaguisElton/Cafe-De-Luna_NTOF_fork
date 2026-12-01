"""Accounts and access: views."""

from accounts.forms import (
    CustomerProfileForm,
    CustomerRegistrationForm,
    LoginForm,
    ProfileForm,
    StaffForm,
)
from accounts.models import LoginAttempt
from accounts.permissions import (
    customer_required,
    is_admin,
    is_team,
    manager_required,
    staff_required,
)
from accounts.session import claim_guest_orders
from core.http import private_order_response
from datetime import timedelta
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.models import Group
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.db import IntegrityError
from django.db import transaction
from django.db.models import F
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
import hashlib
from urllib.parse import unquote, urlsplit


class CafeLoginView(LoginView):
    """Shared sign-in; permissions come from the existing account, never the form."""

    template_name = "accounts/customer_auth.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True
    extra_context = {"register": False}

    def get_success_url(self):
        user = self.request.user
        team = is_team(user)
        home = (
            "admin_dashboard" if is_admin(user) else "dashboard" if team else "customer_dashboard"
        )
        target = self.get_redirect_url()  # Django rejects external or insecure redirect targets.
        if target:
            path = unquote(urlsplit(target).path).rstrip("/")
            auth_paths = {
                reverse(name).rstrip("/")
                for name in (
                    "login",
                    "legacy_login",
                    "admin:login",
                    "customer_register",
                    "logout",
                    "customer_logout",
                )
            }
            wrong_portal = (
                (team and (path == "/my-coffee" or path.startswith("/my-coffee/")))
                or (not team and (path == "/app" or path.startswith("/app/")))
                or (not user.is_staff and (path == "/admin" or path.startswith("/admin/")))
            )
            if path not in auth_paths and not wrong_portal:
                return target
        return reverse(home)

    def post(self, request, *args, **kwargs):
        identity = (
            request.META.get("REMOTE_ADDR", "")
            + "|"
            + request.POST.get("username", "").strip().casefold()[:150]
        )
        self.attempt_key = hashlib.sha256((settings.SECRET_KEY + identity).encode()).hexdigest()
        attempt = LoginAttempt.objects.filter(key=self.attempt_key).first()
        if attempt and attempt.last_attempt < timezone.now() - timedelta(minutes=15):
            attempt.delete()
            attempt = None
        if attempt and attempt.failures >= 5:
            form = self.get_form()
            form.is_valid()
            form.add_error(None, "Too many sign-in attempts. Please try again in 15 minutes.")
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        attempt, _ = LoginAttempt.objects.get_or_create(key=self.attempt_key)
        LoginAttempt.objects.filter(pk=attempt.pk).update(
            failures=F("failures") + 1, last_attempt=timezone.now()
        )
        return super().form_invalid(form)

    def form_valid(self, form):
        LoginAttempt.objects.filter(key=self.attempt_key).delete()
        response = super().form_valid(form)
        claim_guest_orders(self.request, self.request.user)
        return response


def legacy_login(request):
    """Send old staff bookmarks and admin sign-ins to the shared form."""
    target = reverse("login")
    if request.GET:
        target += "?" + request.GET.urlencode()
    return redirect(target, preserve_request=request.method == "POST")


@manager_required
def team(request):
    return render(
        request,
        "accounts/team.html",
        {
            "page": "team",
            "staff": (
                User.objects.prefetch_related("groups")
                .filter(
                    Q(is_superuser=True)
                    | Q(is_staff=True)
                    | Q(groups__name__in=["Managers", "Cashiers"])
                )
                .distinct()
                .order_by("username")
            ),
        },
    )


@manager_required
def staff_add(request):
    form = StaffForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            role = "Managers" if form.cleaned_data["role"] == "manager" else "Cashiers"
            user.groups.add(Group.objects.get_or_create(name=role)[0])
        messages.success(request, "Staff account created.")
        return redirect("team")
    return render(
        request,
        "core/form.html",
        {
            "page": "team",
            "form": form,
            "title": "Add team member",
            "subtitle": (
                "Cashiers handle orders. Managers also manage inventory, menu, reports, and staff."
            ),
            "back": "team",
        },
    )


@manager_required
@require_POST
def staff_toggle(request, pk):
    user = get_object_or_404(
        User.objects.filter(
            Q(is_superuser=True) | Q(is_staff=True) | Q(groups__name__in=["Managers", "Cashiers"])
        ).distinct(),
        pk=pk,
    )
    if user.pk == request.user.pk or user.is_superuser:
        messages.error(
            request, "Your own account and superuser accounts cannot be deactivated here."
        )
    else:
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        messages.success(request, "Account access updated.")
    return redirect("team")


@manager_required
def staff_password(request, pk):
    user = get_object_or_404(
        User.objects.filter(
            Q(is_superuser=True) | Q(is_staff=True) | Q(groups__name__in=["Managers", "Cashiers"])
        ).distinct(),
        pk=pk,
    )
    if user.pk == request.user.pk:
        return redirect("account")
    if user.is_superuser:
        return HttpResponse(
            "Administrator passwords can only be changed by their account owner.", status=403
        )
    form = SetPasswordForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            f"Password updated for {user.username}. Share it with the team member privately.",
        )
        return redirect("team")
    return render(
        request,
        "core/form.html",
        {
            "page": "team",
            "form": form,
            "title": f"Reset password for {user.username}",
            "subtitle": "Set a new password. Existing passwords cannot be viewed.",
            "back": "team",
        },
    )


@staff_required
def account(request):
    profile_form = ProfileForm(
        request.POST if request.POST.get("action") == "profile" else None, instance=request.user
    )
    password_form = PasswordChangeForm(
        request.user, request.POST if request.POST.get("action") == "password" else None
    )
    if request.method == "POST":
        if request.POST.get("action") == "profile" and profile_form.is_valid():
            profile_form.save()
            messages.success(request, "Profile updated.")
            return redirect("account")
        if request.POST.get("action") == "password" and password_form.is_valid():
            user = password_form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Password changed.")
            return redirect("account")
    return render(
        request,
        "accounts/account.html",
        {"page": "account", "profile_form": profile_form, "password_form": password_form},
    )


def customer_register(request):
    if request.user.is_authenticated:
        return redirect("dashboard" if is_team(request.user) else "customer_dashboard")
    form = CustomerRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
                user.groups.add(Group.objects.get_or_create(name="Customers")[0])
            auth_login(request, user)
            claim_guest_orders(request, user)
            messages.success(
                request, "Your account is ready. Your orders and paid receipts will be saved here."
            )
            return redirect("customer_dashboard")
        except IntegrityError:
            form.add_error("username", "That username is already taken. Choose another one.")
    return render(request, "accounts/customer_auth.html", {"form": form, "register": True})


@require_POST
def customer_logout(request):
    auth_logout(request)
    return redirect("shop")


@customer_required
def customer_account(request):
    action = request.POST.get("action") if request.method == "POST" else ""
    profile = CustomerProfileForm(
        request.POST if action == "profile" else None, instance=request.user
    )
    password = PasswordChangeForm(request.user, request.POST if action == "password" else None)
    password.fields["old_password"].widget.attrs.pop("autofocus", None)
    if action == "profile" and profile.is_valid():
        try:
            with transaction.atomic():
                profile.save()
            messages.success(request, "Your coffee name and username are saved.")
            return redirect("customer_account")
        except IntegrityError:
            profile.add_error("username", "That username is already taken. Choose another one.")
    if action == "password" and password.is_valid():
        user = password.save()
        update_session_auth_hash(request, user)
        messages.success(request, "Your password is updated.")
        return redirect("customer_account")
    return private_order_response(
        render(
            request,
            "accounts/customer_account.html",
            {
                "customer_page": "account",
                "profile_form": profile,
                "password_form": password,
                "legacy_username": "@" in request.user.username,
            },
        )
    )
