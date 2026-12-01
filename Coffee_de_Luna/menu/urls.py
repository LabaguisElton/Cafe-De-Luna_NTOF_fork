from django.urls import path
from . import views

urlpatterns = [
    path("app/barista-pick/", views.barista_pick_edit, name="barista_pick_edit"),
    path("app/menu/", views.menu, name="menu"),
    path("app/menu/new/", views.product_edit, name="product_add"),
    path("app/menu/<int:pk>/edit/", views.product_edit, name="product_edit"),
    path("app/menu/categories/new/", views.category_add, name="category_add"),
]
