"""Café service: http."""

from django.core.exceptions import ValidationError
from django.http import JsonResponse
from functools import wraps
import json


def errors_text(exc):
    return " ".join(exc.messages)


def api_errors(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except ValidationError as exc:
            return JsonResponse({"ok": False, "error": errors_text(exc)}, status=400)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError):
            return JsonResponse(
                {"ok": False, "error": "Please check your order details and try again."}, status=400
            )

    return wrapped


def private_order_response(response):
    """Tracking tokens also grant receipt access; keep these responses private."""
    response["Cache-Control"] = "no-store, private, max-age=0"
    # Keep private tokens off other origins while allowing same-origin form posts.
    response["Referrer-Policy"] = "same-origin"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
