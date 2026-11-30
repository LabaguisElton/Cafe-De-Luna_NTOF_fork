from django.contrib import admin
from core.admin import AuditAdmin
from .models import Category, Product, RecipeItem

admin.site.register(Category)
admin.site.register(Product, AuditAdmin)
admin.site.register(RecipeItem, AuditAdmin)
