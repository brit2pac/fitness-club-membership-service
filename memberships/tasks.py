from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from notifications.tasks import notify

from .models import Membership
from .services import purchase


@shared_task
def daily_memberships():
    today = timezone.localdate()
    Membership.objects.filter(
        status="ACTIVE", frozen_from__lte=today, frozen_to__gt=today
    ).update(status="FROZEN")
    Membership.objects.filter(status="FROZEN", frozen_to__lte=today).update(
        status="ACTIVE"
    )
    expired = list(
        Membership.objects.filter(status__in=["ACTIVE", "FROZEN"], end_date__lt=today)
    )
    for item in expired:
        item.status = Membership.Status.EXPIRED
        item.save(update_fields=["status"])
        notify.delay(f"Membership #{item.pk} expired")
        if item.auto_renew:
            purchase(item.member, item.plan, auto_renew=True, today=today)
    for days in (7, 3, 1):
        for pk in Membership.objects.filter(
            status="ACTIVE", end_date=today + timedelta(days=days)
        ).values_list("pk", flat=True):
            notify.delay(f"Membership #{pk} expires in {days} days")
