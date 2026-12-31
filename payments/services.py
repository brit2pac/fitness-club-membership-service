from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urljoin

import stripe
from django.conf import settings
from django.http import HttpRequest
from django.urls import reverse
from rest_framework.exceptions import APIException

from memberships.models import Membership
from plans.models import MembershipPlan

from payments.models import Payment


class PaymentProviderError(APIException):
    status_code = 502
    default_detail = "Stripe could not create a checkout session. Please try again."
    default_code = "stripe_unavailable"


def upgrade_fee(
    current: MembershipPlan,
    new: MembershipPlan,
    remaining_days: int,
    current_price: Decimal | None = None,
) -> Decimal:
    days = Decimal(max(0, remaining_days))
    paid_price = current_price if current_price is not None else current.price
    credit = paid_price / Decimal(current.duration_days) * days
    value = new.price / Decimal(new.duration_days) * days
    return max(Decimal(0), value - credit).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def create_payment(
    membership: Membership,
    payment_type: Payment.Type,
    amount: Decimal,
    request: HttpRequest | None = None,
) -> Payment:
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
    try:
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
            idempotency_key=f"membership-payment-{payment.pk}",
        )
    except stripe.StripeError as exc:
        payment.delete()
        raise PaymentProviderError() from exc
    payment.session_id = session.id
    payment.session_url = session.url
    payment.save(update_fields=["session_id", "session_url"])
    return payment
