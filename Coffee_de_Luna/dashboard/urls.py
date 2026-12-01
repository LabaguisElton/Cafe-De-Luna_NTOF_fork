from django.urls import path
from . import views

urlpatterns = [
    path("app/", views.dashboard, name="dashboard"),
    path("app/admin/", views.admin_dashboard, name="admin_dashboard"),
    path("app/reports/", views.reports, name="reports"),
    path("app/export/<str:kind>/", views.export_csv, name="export_csv"),
]
