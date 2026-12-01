from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from accounts.views import legacy_login

handler403 = "core.errors.permission_denied"
handler404 = "core.errors.page_not_found"

urlpatterns = [
    path("admin/login/", legacy_login),
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("", include("accounts.urls")),
    path("", include("menu.urls")),
    path("", include("inventory.urls")),
    path("", include("orders.urls")),
    path("", include("customers.urls")),
    path("", include("dashboard.urls")),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

admin.site.site_header = "Coffee de Luna Administration"
admin.site.site_title = "Coffee de Luna"
admin.site.index_title = "Account and catalog administration"
