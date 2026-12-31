import stripe
from django.conf import settings
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from payments.models import Payment


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])  # переход из Stripe приходит без JWT
def success(request: Request) -> Response:
    session_id = request.query_params.get("session_id", "")
    payment = (
        Payment.objects.filter(session_id=session_id).exclude(session_id="").first()
    )
    if not payment or not settings.STRIPE_SECRET_KEY:
        return Response({"detail": "Payment session not found."}, status=404)
    try:
        session = stripe.checkout.Session.retrieve(
            session_id, api_key=settings.STRIPE_SECRET_KEY
        )
    except stripe.StripeError:
        return Response({"detail": "Stripe is unavailable."}, status=502)
    if session.payment_status != "paid":
        return Response({"detail": "Payment is pending."}, status=202)
    payment.status = Payment.Status.PAID
    payment.save(update_fields=["status"])
    return Response({"status": payment.status})


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])  # переход из Stripe приходит без JWT
def cancel(request: Request) -> Response:
    return Response(
        {
            "detail": "Payment can be resumed using the checkout URL while the session remains available."
        }
    )
