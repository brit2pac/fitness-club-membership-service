from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from notifications.tasks import notify
from payments.models import Payment
from payments.services import create_payment, upgrade_fee

from .models import Membership

MAX_FREEZE_DAYS = 30
MAX_EXTEND_DAYS = 365


class BusinessError(ValueError):
    pass


@transaction.atomic
def purchase(member, plan, auto_renew=False, request=None, today=None):
    today = today or timezone.localdate()
    if Membership.objects.filter(
        member=member, status__in=["ACTIVE", "FROZEN"]
    ).exists():
        raise BusinessError("Member already has an open membership.")
    membership = Membership.objects.create(
        member=member,
        plan=plan,
        start_date=today,
        end_date=today + timedelta(days=plan.duration_days),
        status=Membership.Status.ACTIVE,
        auto_renew=auto_renew,
        price_at_purchase=plan.price,
    )
    create_payment(membership, Payment.Type.MEMBERSHIP_PURCHASE, plan.price, request)
    transaction.on_commit(
        lambda: notify.delay(f"New membership #{membership.pk}: {plan.name}")
    )
    return membership


@transaction.atomic
def freeze(membership, start, end, today=None):
    today = today or timezone.localdate()
    if membership.status != Membership.Status.ACTIVE or membership.frozen_from:
        raise BusinessError("Only an active, never-frozen membership can be frozen.")
    if not (
        today <= start < end <= membership.end_date and start >= membership.start_date
    ):
        raise BusinessError("Freeze dates must be within the membership validity.")
    days = (end - start).days
    if days > MAX_FREEZE_DAYS:
        raise BusinessError("Freeze cannot exceed 30 days.")
    membership.frozen_from, membership.frozen_to = start, end
    membership.end_date += timedelta(days=days)
    if start <= today:
        membership.status = Membership.Status.FROZEN
    membership.save()
    transaction.on_commit(
        lambda: notify.delay(f"Membership #{membership.pk} freeze scheduled")
    )
    return membership


@transaction.atomic
def resume(membership, today=None):
    today = today or timezone.localdate()
    if membership.status != Membership.Status.FROZEN:
        raise BusinessError("Membership is not frozen.")
    if today < membership.frozen_to:
        membership.end_date -= membership.frozen_to - max(today, membership.frozen_from)
        membership.frozen_to = today
    membership.status = Membership.Status.ACTIVE
    membership.save()
    return membership


@transaction.atomic
def cancel(membership):
    if membership.status == Membership.Status.EXPIRED:
        raise BusinessError("Membership has already ended.")
    membership.status = Membership.Status.EXPIRED
    membership.auto_renew = False
    membership.save()
    transaction.on_commit(
        lambda: notify.delay(f"Membership #{membership.pk} cancelled")
    )
    return membership


@transaction.atomic
def upgrade(membership, plan, request=None, today=None):
    today = today or timezone.localdate()
    ranks = {"BASIC": 0, "STANDARD": 1, "PREMIUM": 2}
    if membership.status != Membership.Status.ACTIVE or today >= membership.end_date:
        raise BusinessError("Only a current active membership can be upgraded.")
    if (
        plan.price <= membership.plan.price
        or ranks[plan.tier] <= ranks[membership.plan.tier]
    ):
        raise BusinessError("Upgrade requires a higher price and tier.")
    amount = upgrade_fee(membership.plan, plan, (membership.end_date - today).days)
    membership.plan = plan
    membership.save(update_fields=["plan"])
    create_payment(membership, Payment.Type.UPGRADE_FEE, amount, request)
    return membership


@transaction.atomic
def extend(membership, days):
    """Ручное продление абонемента администратором на указанное число дней."""
    if membership.status not in (Membership.Status.ACTIVE, Membership.Status.FROZEN):
        raise BusinessError("Only an active or frozen membership can be extended.")
    if not 1 <= days <= MAX_EXTEND_DAYS:
        raise BusinessError(f"Extension must be from 1 to {MAX_EXTEND_DAYS} days.")
    membership.end_date += timedelta(days=days)
    membership.save(update_fields=["end_date"])
    transaction.on_commit(
        lambda: notify.delay(f"Membership #{membership.pk} extended by {days} days"),
        robust=True,
    )
    return membership
