from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urljoin

import stripe
from django.conf import settings
from django.urls import reverse

from .models import Payment


def upgrade_fee(current, new, remaining_days):
    days = Decimal(max(0, remaining_days))
    credit = current.price / Decimal(current.duration_days) * days
    value = new.price / Decimal(new.duration_days) * days
    return max(Decimal(0), value - credit).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def create_payment(membership, payment_type, amount, request=None):
    payment = Payment.objects.create(
        membership=membership, type=payment_type, money_to_pay=amount
    )
    if not settings.STRIPE_SECRET_KEY or amount == 0:
        return payment
    if request is not None:
        success_base = request.build_absolute_uri(reverse("payment-success"))
        cancel = request.build_absolute_uri(reverse("payment-cancel"))
    else:
        base_url = settings.PUBLIC_BASE_URL.rstrip("/") + "/"
        success_base = urljoin(base_url, reverse("payment-success").lstrip("/"))
        cancel = urljoin(base_url, reverse("payment-cancel").lstrip("/"))
    success = success_base + "?session_id={CHECKOUT_SESSION_ID}"
    session = stripe.checkout.Session.create(
        api_key=settings.STRIPE_SECRET_KEY,
        mode="payment",
        line_items=[
            {
                "price_data": {
                    "currency": "usd",
                    "unit_amount": int(amount * 100),
                    "product_data": {"name": membership.plan.name},
                },
                "quantity": 1,
            }
        ],
        success_url=success,
        cancel_url=cancel,
        client_reference_id=str(payment.pk),
    )
    payment.session_id = session.id
    payment.session_url = session.url
    payment.save(update_fields=["session_id", "session_url"])
    return payment
