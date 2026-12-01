from django.urls import path
from . import views

urlpatterns = [
    path("app/service/", views.service_settings, name="service_settings"),
]
