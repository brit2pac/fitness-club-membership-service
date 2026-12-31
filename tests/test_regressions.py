from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest
import stripe

from memberships import services
from memberships.models import Membership
from payments.models import Payment

pytestmark = pytest.mark.django_db

CREATE = "payments.services.stripe.checkout.Session.create"


# --- удаление тарифа ---------------------------------------------------------


def test_delete_plan_with_memberships_returns_409(login, admin_member, membership):
    response = login(admin_member).delete(f"/plans/{membership.plan_id}/")
    assert response.status_code == 409
    assert "memberships" in response.json()["detail"]


def test_delete_unused_plan_returns_204(login, admin_member, membership, plans):
    response = login(admin_member).delete(f"/plans/{plans[1].pk}/")
    assert response.status_code == 204


def test_delete_plan_is_admin_only(login, member, plans):
    assert login(member).delete(f"/plans/{plans[1].pk}/").status_code == 403


# --- сбой Stripe -------------------------------------------------------------


def test_purchase_stripe_failure_returns_502_and_leaves_no_membership(
    login, member, plans, settings
):
    settings.STRIPE_SECRET_KEY = "test-placeholder"
    with patch(CREATE, side_effect=stripe.StripeError("boom")):
        response = login(member).post(
            "/memberships/", {"plan_id": plans[0].pk}, format="json"
        )
    assert response.status_code == 502
    assert not Membership.objects.filter(member=member).exists()
    assert not Payment.objects.exists()


def test_purchase_can_be_retried_after_stripe_failure(member, plans, settings):
    settings.STRIPE_SECRET_KEY = "test-placeholder"
    with patch(CREATE, side_effect=stripe.StripeError("boom")):
        with pytest.raises(services.PaymentProviderError):
            services.purchase(member, plans[0], today=date(2026, 1, 1))
    settings.STRIPE_SECRET_KEY = ""
    with patch("memberships.services.notify.delay"):
        item = services.purchase(member, plans[0], today=date(2026, 1, 1))
    assert item.status == Membership.Status.ACTIVE


def test_upgrade_stripe_failure_restores_plan_and_price(membership, plans, settings):
    settings.STRIPE_SECRET_KEY = "test-placeholder"
    with patch(CREATE, side_effect=stripe.StripeError("boom")):
        with pytest.raises(services.PaymentProviderError):
            services.upgrade(membership, plans[1], today=date(2026, 1, 16))
    membership.refresh_from_db()
    assert membership.plan == plans[0]
    assert membership.price_at_purchase == Decimal(30)
    assert not membership.payments.filter(type=Payment.Type.UPGRADE_FEE).exists()


def test_upgrade_api_stripe_failure_returns_502(
    login, member, membership, plans, settings
):
    # абонемент из фикстуры уже истёк по реальной дате, поэтому продлеваем его
    Membership.objects.filter(pk=membership.pk).update(end_date=date(2099, 1, 1))
    settings.STRIPE_SECRET_KEY = "test-placeholder"
    with patch(CREATE, side_effect=stripe.StripeError("boom")):
        response = login(member).post(
            f"/memberships/{membership.pk}/upgrade/?plan_id={plans[1].pk}"
        )
    assert response.status_code == 502


# --- цена доплаты при повышении тарифа ---------------------------------------


def test_upgrade_fee_uses_price_actually_paid(membership, plans):
    # администратор меняет цену тарифа уже после покупки
    plans[0].price = Decimal(10)
    plans[0].save()
    services.upgrade(membership, plans[1], today=date(2026, 1, 16))
    fee = membership.payments.get(type=Payment.Type.UPGRADE_FEE).money_to_pay
    assert fee == Decimal(15)  # зачёт 30/30*15 дней, а не по новой цене 10


def test_upgrade_updates_price_at_purchase(membership, plans):
    services.upgrade(membership, plans[1], today=date(2026, 1, 16))
    membership.refresh_from_db()
    assert membership.price_at_purchase == plans[1].price


# --- ежедневная задача --------------------------------------------------------


def test_daily_task_continues_after_failed_renewal(membership, other_member, plans):
    from memberships.tasks import daily_memberships

    with patch("memberships.services.notify.delay"):
        second = services.purchase(other_member, plans[0], today=date(2026, 1, 1))
    Membership.objects.update(auto_renew=True)
    with (
        patch("memberships.tasks.notify.delay"),
        patch(
            "memberships.tasks.purchase", side_effect=[RuntimeError("boom"), None]
        ) as renew,
    ):
        daily_memberships()
    assert renew.call_count == 2  # сбой первого продления не остановил второе
    membership.refresh_from_db()
    second.refresh_from_db()
    assert membership.status == Membership.Status.EXPIRED
    assert second.status == Membership.Status.EXPIRED


# --- пагинация -----------------------------------------------------------------


def test_list_endpoints_are_paginated(login, admin_member, membership):
    client = login(admin_member)
    for url in ("/plans/", "/memberships/"):
        body = client.get(url).json()
        assert {"count", "next", "previous", "results"} <= body.keys()
        assert body["count"] >= 1


# --- одновременная покупка ------------------------------------------------------


def test_purchase_race_returns_business_error(member, plans):
    from django.db import IntegrityError

    with patch("memberships.services.Membership.objects.create") as create:
        create.side_effect = IntegrityError("duplicate open membership")
        with pytest.raises(services.BusinessError):
            services.purchase(member, plans[0], today=date(2026, 1, 1))
