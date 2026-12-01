from django.db.models import F
from inventory.models import Ingredient
from orders.models import Order
from core.services import shop_settings
from menu.barista import featured_pick
from accounts.permissions import is_admin, is_manager, is_team, is_customer
from core.version import APP_VERSION


def shop_context(request):
    context = {
        "shop_name": "Coffee de Luna",
        "is_manager": is_manager(request.user),
        "is_admin": is_admin(request.user),
        "app_version": APP_VERSION,
        "is_team": is_team(request.user),
        "is_customer": is_customer(request.user),
    }
    service = shop_settings()
    context.update(
        {
            "cafe_service": service,
            "barista_pick": (
                request._barista_pick if hasattr(request, "_barista_pick") else featured_pick()
            ),
        }
    )
    if is_team(request.user):
        context["low_stock_count"] = Ingredient.objects.filter(
            is_active=True, quantity__lte=F("reorder_level")
        ).count()
        context["open_order_count"] = Order.objects.filter(
            status__in=["pending", "preparing", "ready"]
        ).count()
    return context
