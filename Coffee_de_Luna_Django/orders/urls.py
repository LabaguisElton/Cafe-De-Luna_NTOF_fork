from django.urls import path
from . import views

urlpatterns = [
    path('app/brew-board/', views.brew_board, name='brew_board'),
    path('app/brew-board/status/', views.brew_board_status, name='brew_board_status'),
    path('', views.shop, name='shop'),
    path('order/submit/', views.submit_order, name='submit_order'),
    path('order/track/<uuid:token>/', views.tracking, name='tracking'),
    path('order/track/<uuid:token>/status/', views.tracking_status, name='tracking_status'),
    path('order/receipt/<uuid:token>/', views.customer_receipt, name='customer_receipt'),
    path('app/counter/', views.pos, name='pos'),
    path('app/orders/', views.orders, name='orders'),
    path('app/orders/<int:pk>/', views.order_detail, name='order_detail'),
    path('app/orders/<int:pk>/action/', views.order_action, name='order_action'),
    path('app/orders/<int:pk>/receipt/', views.receipt, name='receipt'),
]
