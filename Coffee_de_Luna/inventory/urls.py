from django.urls import path
from . import views

urlpatterns = [
    path("app/pantry/", views.pantry_planner, name="pantry_planner"),
    path("app/inventory/", views.inventory, name="inventory"),
    path("app/inventory/choices/", views.ingredient_choices, name="ingredient_choices"),
    path("app/inventory/new/", views.ingredient_edit, name="ingredient_add"),
    path("app/inventory/<int:pk>/edit/", views.ingredient_edit, name="ingredient_edit"),
    path("app/inventory/adjust/", views.adjustment, name="adjustment"),
    path("app/inventory/movements/", views.movements, name="movements"),
    path("app/stock/", views.stock_receipts, name="stock_receipts"),
    path("app/stock/add/", views.stock_add, name="stock_add"),
    path("app/purchases/", views.stock_receipts, name="purchases"),
    path("app/purchases/receive/", views.stock_add, name="receive"),
]
