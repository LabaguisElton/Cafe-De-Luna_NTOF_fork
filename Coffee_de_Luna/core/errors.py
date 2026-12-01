"""Friendly error screens that render without database context processors."""

from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponse
from django.template.loader import get_template

from .version import APP_VERSION


def is_asset_path(request):
    prefixes = tuple(
        "/" + urlsplit(value).path.lstrip("/")
        for value in (settings.STATIC_URL, settings.MEDIA_URL)
        if value and urlsplit(value).path.strip("/")
    )
    return request.path_info.startswith(prefixes)


def error_response(request, status):
    # Do not expose exception details, private order tokens or the requested URL.
    context = {
        "app_version": APP_VERSION,
        "error_status": status,
        "is_admin_error": request.path_info.rstrip("/") == "/app/admin",
    }
    html = get_template(f"errors/{status}.html").render(context)
    response = HttpResponse(html, status=status, content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-store, private, max-age=0"
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "same-origin"
    response.luna_error_page = True
    return response


def page_not_found(request, exception=None):
    if is_asset_path(request):
        return HttpResponse("Not found.", status=404, content_type="text/plain; charset=utf-8")
    return error_response(request, 404)


def permission_denied(request, exception=None):
    return error_response(request, 403)
