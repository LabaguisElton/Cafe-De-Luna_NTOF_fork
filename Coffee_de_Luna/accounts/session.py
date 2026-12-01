"""Accounts and access: session."""

from accounts.permissions import is_customer
from orders.models import Order
import uuid


def session_order_tokens(request):
    """Treat old or malformed history entries as absent rather than crashing."""
    tokens = []
    for value in request.session.get("online_orders", [])[-30:]:
        try:
            tokens.append(uuid.UUID(str(value)))
        except (ValueError, TypeError, AttributeError):
            continue
    return tokens


def claim_guest_orders(request, user):
    if is_customer(user):
        Order.objects.filter(
            source="online", customer__isnull=True, token__in=session_order_tokens(request)
        ).update(customer=user)
