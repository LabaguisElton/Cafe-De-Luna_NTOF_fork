from .errors import is_asset_path, page_not_found


class PrivatePagesMiddleware:
    """Prevent authenticated screens from being reused after logout."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(
            (
                "/app/",
                "/login/",
                "/admin/",
                "/sign-in/",
                "/create-account/",
                "/my-orders/",
                "/my-coffee/",
            )
        ) or (request.path == "/" and request.user.is_authenticated):
            response["Cache-Control"] = "no-store, private, max-age=0"
            response["Pragma"] = "no-cache"
        return response


class FriendlyNotFoundMiddleware:
    """Show the café's HTML 404 screen in local development as well as production."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        accept = request.headers.get("Accept", "").lower()
        wants_html = not accept or "text/html" in accept or accept.strip() == "*/*"
        if (
            response.status_code == 404
            and not response.streaming
            and request.method in ("GET", "HEAD")
            and not getattr(response, "luna_error_page", False)
            and response.get("Content-Type", "").split(";")[0] == "text/html"
            and wants_html
            and not is_asset_path(request)
        ):
            friendly = page_not_found(request)
            replaced = {
                "content-type",
                "content-length",
                "cache-control",
                "x-robots-tag",
                "referrer-policy",
            }
            for key, value in response.items():
                if key.lower() not in replaced:
                    friendly[key] = value
            friendly.cookies = response.cookies
            return friendly
        return response
