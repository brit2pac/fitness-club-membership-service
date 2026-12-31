from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest

from memberships import services
from memberships.models import Membership
from payments.models import Payment
from payments.services import upgrade_fee

pytestmark = pytest.mark.django_db


def test_purchase_and_duplicate(membership, member, plans):
    assert membership.end_date == date(2026, 1, 31)
    assert membership.payments.get().money_to_pay == Decimal(30)
    with pytest.raises(services.BusinessError):
        services.purchase(member, plans[0])


def test_freeze_resume(membership):
    with patch("memberships.services.notify.delay"):
        services.freeze(
            membership, date(2026, 1, 5), date(2026, 1, 10), today=date(2026, 1, 5)
        )
    assert membership.status == "FROZEN"
    assert membership.end_date == date(2026, 2, 5)
    services.resume(membership, today=date(2026, 1, 8))
    assert membership.status == "ACTIVE"
    assert membership.end_date == date(2026, 2, 3)
    with pytest.raises(services.BusinessError):
        services.freeze(
            membership, date(2026, 1, 9), date(2026, 1, 11), today=date(2026, 1, 9)
        )


def test_invalid_freeze(membership):
    with pytest.raises(services.BusinessError):
        services.freeze(
            membership, date(2025, 12, 31), date(2026, 1, 2), today=date(2026, 1, 1)
        )
    with pytest.raises(services.BusinessError):
        services.resume(membership)


def test_upgrade(membership, plans):
    services.upgrade(membership, plans[1], today=date(2026, 1, 16))
    assert membership.plan == plans[1]
    assert membership.payments.get(
        type=Payment.Type.UPGRADE_FEE
    ).money_to_pay == Decimal(15)
    with pytest.raises(services.BusinessError):
        services.upgrade(membership, plans[0], today=date(2026, 1, 16))


def test_fee_zero(plans):
    assert upgrade_fee(plans[1], plans[0], 10) == 0
    assert upgrade_fee(plans[0], plans[1], -1) == 0


def test_cancel(membership):
    with patch("memberships.services.notify.delay"):
        services.cancel(membership)
    assert membership.status == Membership.Status.EXPIRED
    with pytest.raises(services.BusinessError):
        services.cancel(membership)


def test_plan_api(login, admin_member, plans):
    client = login(admin_member)
    response = client.get("/plans/", {"tier": "BASIC"})
    assert response.status_code == 200
    assert len(response.json()["results"]) == 1
    assert client.get(f"/plans/{plans[0].pk}/").status_code == 200
    response = client.post(
        "/plans/",
        {
            "name": "Invalid",
            "code": "invalid",
            "duration_days": 0,
            "price": "20.00",
            "tier": "BASIC",
        },
        format="json",
    )
    assert response.status_code == 400


def test_membership_api(login, member, membership):
    client = login(member)
    assert client.get("/memberships/", {"status": "ACTIVE"}).status_code == 200
    assert (
        client.get(f"/memberships/{membership.pk}/").json()["plan"]["code"] == "basic"
    )
    response = client.post(
        f"/memberships/{membership.pk}/freeze/?from=invalid&to=invalid"
    )
    assert response.status_code == 400


def test_payment_endpoints(api):
    assert api.get("/payments/success/").status_code == 404
    assert api.get("/payments/cancel/").status_code == 200


def test_checkout_session(membership, rf, settings):
    from payments.services import create_payment

    settings.STRIPE_SECRET_KEY = "test-placeholder"
    request = rf.get("/")
    with patch("payments.services.stripe.checkout.Session.create") as create:
        create.return_value.id = "cs_test_example"
        create.return_value.url = "https://checkout.example.test/session"
        payment = create_payment(
            membership, Payment.Type.UPGRADE_FEE, Decimal("12.50"), request
        )
    assert payment.session_id == "cs_test_example"
    assert create.call_args.kwargs["line_items"][0]["price_data"]["unit_amount"] == 1250
    assert "{CHECKOUT_SESSION_ID}" in create.call_args.kwargs["success_url"]


def test_payment_success(api, membership, settings):
    payment = membership.payments.get()
    payment.session_id = "cs_test_example"
    payment.save()
    settings.STRIPE_SECRET_KEY = "test-placeholder"
    with patch("payments.views.stripe.checkout.Session.retrieve") as retrieve:
        retrieve.return_value.payment_status = "paid"
        response = api.get("/payments/success/", {"session_id": payment.session_id})
    assert response.status_code == 200
    payment.refresh_from_db()
    assert payment.status == Payment.Status.PAID


def test_daily_expiration(membership):
    from memberships.tasks import daily_memberships

    membership.auto_renew = True
    membership.save()
    with (
        patch("memberships.tasks.notify.delay"),
        patch("memberships.services.notify.delay"),
    ):
        daily_memberships()
    membership.refresh_from_db()
    assert membership.status == "EXPIRED"
    assert (
        Membership.objects.filter(member=membership.member, status="ACTIVE").count()
        == 1
    )


def test_telegram(settings):
    from notifications.services import send_message

    settings.TELEGRAM_BOT_TOKEN = "placeholder"
    settings.TELEGRAM_CHAT_ID = "123"
    with patch("notifications.services.requests.post") as post:
        assert send_message("Example")
        assert post.call_args.kwargs["json"]["text"] == "Example"


def test_extend_service(membership):
    with patch("memberships.services.notify.delay"):
        services.extend(membership, 10)
    membership.refresh_from_db()
    assert membership.end_date == date(2026, 2, 10)
    with pytest.raises(services.BusinessError):
        services.extend(membership, 0)
    with pytest.raises(services.BusinessError):
        services.extend(membership, services.MAX_EXTEND_DAYS + 1)
    membership.status = Membership.Status.EXPIRED
    with pytest.raises(services.BusinessError):
        services.extend(membership, 5)
