from django.contrib import admin
from core.admin import AuditAdmin
from .models import Ingredient, Purchase, StockMovement


@admin.register(Ingredient)
class IngredientAdmin(AuditAdmin):
    list_display = ["name", "sku", "quantity", "unit", "reorder_level", "is_active"]
    search_fields = ["name", "sku"]


admin.site.register(Purchase, AuditAdmin)
admin.site.register(StockMovement, AuditAdmin)
