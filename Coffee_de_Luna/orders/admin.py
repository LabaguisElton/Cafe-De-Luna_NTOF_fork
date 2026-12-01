from django.contrib import admin
from core.admin import AuditAdmin
from .models import Order, OrderItem, OrderIngredient, OrderEvent


@admin.register(Order)
class OrderAdmin(AuditAdmin):
    list_display = ["number", "customer_name", "status", "paid", "total", "created_at"]
    list_filter = ["status", "paid", "source"]
    search_fields = ["customer_name"]


for model in [OrderItem, OrderIngredient, OrderEvent]:
    admin.site.register(model, AuditAdmin)
