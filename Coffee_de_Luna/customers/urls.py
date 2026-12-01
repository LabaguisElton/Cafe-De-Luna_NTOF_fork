from django.urls import path
from . import views

urlpatterns = [
    path("my-coffee/shelf/", views.coffee_shelf, name="coffee_shelf"),
    path("my-coffee/save/<int:pk>/", views.save_cup, name="save_cup"),
    path("my-coffee/usual/<int:pk>/", views.saved_cup_action, name="saved_cup_action"),
    path("my-coffee/preferences/", views.taste_preferences, name="taste_preferences"),
    path("my-coffee/journal/", views.brew_journal, name="brew_journal"),
    path("my-coffee/taste/<int:pk>/", views.review_drink, name="review_drink"),
    path("my-coffee/journal/<int:pk>/remove/", views.delete_review, name="delete_review"),
    path("app/feedback/", views.coffee_feedback, name="coffee_feedback"),
    path("my-orders/", views.my_orders, name="my_orders"),
    path("my-coffee/", views.customer_dashboard, name="customer_dashboard"),
    path("my-orders/<uuid:token>/again/", views.reorder, name="reorder"),
]
