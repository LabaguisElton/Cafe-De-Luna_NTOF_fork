"""Café service: views."""

from accounts.permissions import manager_required
from core.forms import CafeSettingsForm
from core.models import CafeSettings
from core.services import shop_settings
from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect
from django.shortcuts import render


@manager_required
def service_settings(request):
    instance = shop_settings()
    form = CafeSettingsForm(request.POST if request.method == "POST" else None, instance=instance)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            locked, _ = CafeSettings.objects.select_for_update().get_or_create(pk=1)
            for field in form.Meta.fields:
                setattr(locked, field, form.cleaned_data[field])
            locked.updated_by = request.user
            locked.full_clean()
            locked.save()
        messages.success(request, "Your café service update is live on the customer menu.")
        return redirect("service_settings")
    return render(request, "core/service_settings.html", {"page": "service", "form": form})
