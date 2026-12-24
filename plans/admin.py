from django.contrib import admin

from .models import MembershipPlan


@admin.register(MembershipPlan)
class MembershipPlanAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "tier", "duration_days", "price")
    list_filter = ("tier",)
    search_fields = ("name", "code")
    prepopulated_fields = {"code": ("name",)}
