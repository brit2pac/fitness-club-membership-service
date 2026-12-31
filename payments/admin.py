from django.contrib import admin

from payments.models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "membership", "type", "status", "money_to_pay")
    list_filter = ("status", "type")
    search_fields = ("session_id", "membership__member__email")
    raw_id_fields = ("membership",)
