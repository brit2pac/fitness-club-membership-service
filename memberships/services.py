from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.http import HttpRequest
from django.utils import timezone

from memberships.models import Membership
from notifications.tasks import notify
from payments.models import Payment
from payments.services import PaymentProviderError, create_payment, upgrade_fee
from plans.models import MembershipPlan
from users.models import User

MAX_FREEZE_DAYS = 30
MAX_EXTEND_DAYS = 365


class BusinessError(ValueError):
    pass


def purchase(
    member: User,
    plan: MembershipPlan,
    auto_renew: bool = False,
    request: HttpRequest | None = None,
    today: date | None = None,
) -> Membership:
    today = today or timezone.localdate()
    with transaction.atomic():
        if Membership.objects.filter(
            member=member, status__in=["ACTIVE", "FROZEN"]
        ).exists():
            raise BusinessError("Member already has an open membership.")
        try:
            membership = Membership.objects.create(
                member=member,
                plan=plan,
                start_date=today,
                end_date=today + timedelta(days=plan.duration_days),
                status=Membership.Status.ACTIVE,
                auto_renew=auto_renew,
                price_at_purchase=plan.price,
            )
        except IntegrityError as exc:  # два одновременных запроса на покупку
            raise BusinessError("Member already has an open membership.") from exc
    try:
        create_payment(
            membership, Payment.Type.MEMBERSHIP_PURCHASE, plan.price, request
        )
    except PaymentProviderError:
        with transaction.atomic():
            membership.delete()
        raise
    notify.delay(f"New membership #{membership.pk}: {plan.name}")
    return membership


@transaction.atomic
def freeze(
    membership: Membership, start: date, end: date, today: date | None = None
) -> Membership:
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
def resume(membership: Membership, today: date | None = None) -> Membership:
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
def cancel(membership: Membership) -> Membership:
    if membership.status == Membership.Status.EXPIRED:
        raise BusinessError("Membership has already ended.")
    membership.status = Membership.Status.EXPIRED
    membership.auto_renew = False
    membership.save()
    transaction.on_commit(
        lambda: notify.delay(f"Membership #{membership.pk} cancelled")
    )
    return membership


def upgrade(
    membership: Membership,
    plan: MembershipPlan,
    request: HttpRequest | None = None,
    today: date | None = None,
) -> Membership:
    today = today or timezone.localdate()
    ranks = {"BASIC": 0, "STANDARD": 1, "PREMIUM": 2}
    with transaction.atomic():
        current = (
            Membership.objects.select_for_update()
            .select_related("plan")
            .get(pk=membership.pk)
        )
        if current.status != Membership.Status.ACTIVE or today >= current.end_date:
            raise BusinessError("Only a current active membership can be upgraded.")
        if (
            plan.price <= current.plan.price
            or ranks[plan.tier] <= ranks[current.plan.tier]
        ):
            raise BusinessError("Upgrade requires a higher price and tier.")
        amount = upgrade_fee(
            current.plan,
            plan,
            (current.end_date - today).days,
            current_price=current.price_at_purchase,
        )
        previous_plan = current.plan
        previous_price = current.price_at_purchase
        current.plan = plan
        current.price_at_purchase = plan.price
        current.save(update_fields=["plan", "price_at_purchase"])
    try:
        create_payment(current, Payment.Type.UPGRADE_FEE, amount, request)
    except PaymentProviderError:
        with transaction.atomic():
            current = Membership.objects.select_for_update().get(pk=current.pk)
            if current.plan_id == plan.pk:
                current.plan = previous_plan
                current.price_at_purchase = previous_price
                current.save(update_fields=["plan", "price_at_purchase"])
        raise
    membership.refresh_from_db()
    return membership


@transaction.atomic
def extend(membership: Membership, days: int) -> Membership:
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
