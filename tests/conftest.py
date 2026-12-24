from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from memberships import services
from plans.models import MembershipPlan

PASSWORD = "Str0ng-Pass-9421"


@pytest.fixture
def member():
    return get_user_model().objects.create_user(
        email="sample@example.test", password=PASSWORD
    )


@pytest.fixture
def other_member():
    return get_user_model().objects.create_user(
        email="other@example.test", password=PASSWORD
    )


@pytest.fixture
def admin_member():
    return get_user_model().objects.create_superuser(
        email="admin@example.test", password=PASSWORD
    )


@pytest.fixture
def plans():
    basic = MembershipPlan.objects.create(
        name="Basic", code="basic", duration_days=30, price=Decimal(30), tier="BASIC"
    )
    premium = MembershipPlan.objects.create(
        name="Premium",
        code="premium",
        duration_days=30,
        price=Decimal(60),
        tier="PREMIUM",
    )
    return basic, premium


@pytest.fixture
def membership(member, plans):
    with patch("memberships.services.notify.delay"):
        return services.purchase(member, plans[0], today=date(2026, 1, 1))


@pytest.fixture
def api():
    """Клиент без токена."""
    return APIClient()


@pytest.fixture
def login():
    """Возвращает клиент с JWT в заголовке Authorize, полученным через API."""

    def _login(user):
        client = APIClient()
        response = client.post(
            "/users/token/",
            {"email": user.email, "password": PASSWORD},
            format="json",
        )
        assert response.status_code == 200
        client.credentials(HTTP_AUTHORIZE=f"Bearer {response.json()['access']}")
        return client

    return _login
