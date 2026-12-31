import logging
from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from notifications.tasks import notify

from memberships.models import Membership
from memberships.services import purchase

logger = logging.getLogger(__name__)


@shared_task
def daily_memberships() -> None:
    today = timezone.localdate()
    Membership.objects.filter(
        status="ACTIVE", frozen_from__lte=today, frozen_to__gt=today
    ).update(status="FROZEN")
    Membership.objects.filter(status="FROZEN", frozen_to__lte=today).update(
        status="ACTIVE"
    )
    expired_ids = list(
        Membership.objects.filter(
            status__in=["ACTIVE", "FROZEN"], end_date__lt=today
        ).values_list("pk", flat=True)
    )
    for membership_id in expired_ids:
        try:
            with transaction.atomic():
                item = (
                    Membership.objects.select_for_update()
                    .select_related("member", "plan")
                    .get(pk=membership_id)
                )
                if item.status not in (
                    Membership.Status.ACTIVE,
                    Membership.Status.FROZEN,
                ):
                    continue
                member, plan, auto_renew = item.member, item.plan, item.auto_renew
                item.status = Membership.Status.EXPIRED
                item.save(update_fields=["status"])
        except Exception:
            logger.exception("Could not mark membership %s as expired", membership_id)
            continue

        if auto_renew:
            try:
                purchase(member, plan, auto_renew=True, today=today)
            except Exception:
                logger.exception("Could not renew membership %s", membership_id)
        try:
            notify.delay(f"Membership #{membership_id} expired")
        except Exception:
            logger.exception("Could not queue expiration notice for %s", membership_id)
    for days in (7, 3, 1):
        membership_ids = Membership.objects.filter(
            status="ACTIVE", end_date=today + timedelta(days=days)
        ).values_list("pk", flat=True)
        for membership_id in membership_ids:
            try:
                notify.delay(f"Membership #{membership_id} expires in {days} days")
            except Exception:
                logger.exception(
                    "Could not queue reminder for membership %s", membership_id
                )
