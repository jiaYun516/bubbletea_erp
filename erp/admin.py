from django.contrib import admin

from .models import (
    Attendance, Employee, Ingredient, Order, OrderItem, Payroll, Product, Recipe,
    Transaction,
)

admin.site.site_header = "手搖飲店 ERP 後台"
admin.site.site_title = "手搖飲店 ERP"


class RecipeInline(admin.TabularInline):
    model = Recipe
    extra = 1


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "price")
    inlines = [RecipeInline]


@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ("name", "unit", "stock", "safety_stock", "reorder_qty", "unit_cost")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "created_at", "created_by", "total")
    inlines = [OrderItemInline]


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("name", "title", "pay_type", "monthly_salary", "hourly_wage", "user")


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    """忘記打下班卡時，超級管理員在這裡補上下班時間。"""
    list_display = ("employee", "clock_in", "clock_out", "worked")
    list_filter = ("employee",)

    @admin.display(description="工時(小時)")
    def worked(self, obj):
        return "上班中/未下班" if obj.is_open else obj.hours


@admin.register(Payroll)
class PayrollAdmin(admin.ModelAdmin):
    list_display = ("month", "employee", "amount", "paid_at")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("date", "kind", "category", "amount", "note")
    list_filter = ("kind", "category")
