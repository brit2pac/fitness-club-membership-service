from django.contrib import admin, messages

from memberships import services
from memberships.models import Membership


def extend_action(days):
    @admin.action(description=f"Продлить на {days} дн.")
    def run(modeladmin, request, queryset):
        done = 0
        for membership in queryset:
            try:
                services.extend(membership, days)
                done += 1
            except services.BusinessError as exc:
                modeladmin.message_user(
                    request, f"Абонемент #{membership.pk}: {exc}", messages.WARNING
                )
        if done:
            modeladmin.message_user(
                request, f"Продлено абонементов: {done}.", messages.SUCCESS
            )

    run.__name__ = f"extend_{days}_days"
    return run


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "member",
        "plan",
        "status",
        "start_date",
        "end_date",
        "auto_renew",
    )
    list_filter = ("status", "auto_renew", "plan__tier")
    search_fields = ("member__email",)
    raw_id_fields = ("member",)
    actions = [extend_action(7), extend_action(30)]
