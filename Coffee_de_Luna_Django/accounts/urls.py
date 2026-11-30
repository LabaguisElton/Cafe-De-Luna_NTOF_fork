from django.urls import path
from . import views
from django.contrib.auth.views import LogoutView

urlpatterns = [
    path('my-coffee/account/', views.customer_account, name='customer_account'),
    path('sign-in/', views.CustomerLoginView.as_view(), name='customer_login'),
    path('create-account/', views.customer_register, name='customer_register'),
    path('sign-out/', views.customer_logout, name='customer_logout'),
    path('login/', views.CafeLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('app/team/', views.team, name='team'),
    path('app/team/new/', views.staff_add, name='staff_add'),
    path('app/team/<int:pk>/toggle/', views.staff_toggle, name='staff_toggle'),
    path('app/team/<int:pk>/password/', views.staff_password, name='staff_password'),
    path('app/account/', views.account, name='account'),
]
