import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

PASSWORD = "Str0ng-Pass-9421"  # совпадает с conftest.py
pytestmark = pytest.mark.django_db


def test_register(api):
    response = api.post(
        "/users/",
        {"email": "new@example.test", "password": PASSWORD, "first_name": "Ann"},
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new@example.test"
    assert "password" not in body


def test_register_rejects_duplicate_and_weak_password(api, member):
    duplicate = api.post(
        "/users/", {"email": member.email, "password": PASSWORD}, format="json"
    )
    assert duplicate.status_code == 400
    weak = api.post(
        "/users/", {"email": "weak@example.test", "password": "12345678"}, format="json"
    )
    assert weak.status_code == 400


def test_register_cannot_make_staff(api):
    response = api.post(
        "/users/",
        {"email": "boss@example.test", "password": PASSWORD, "is_staff": True},
        format="json",
    )
    assert response.status_code == 201
    assert not get_user_model().objects.get(email="boss@example.test").is_staff


def test_token_and_refresh(api, member):
    response = api.post(
        "/users/token/", {"email": member.email, "password": PASSWORD}, format="json"
    )
    assert response.status_code == 200
    tokens = response.json()
    assert {"access", "refresh"} <= tokens.keys()
    refreshed = api.post(
        "/users/token/refresh/", {"refresh": tokens["refresh"]}, format="json"
    )
    assert refreshed.status_code == 200
    assert "access" in refreshed.json()


def test_token_rejects_wrong_password(api, member):
    response = api.post(
        "/users/token/", {"email": member.email, "password": "wrong"}, format="json"
    )
    assert response.status_code == 401


def test_me_requires_token(api):
    assert api.get("/users/me/").status_code == 401


def test_authorize_header_is_used_not_authorization(login, member):
    client = login(member)
    assert client.get("/users/me/").json()["email"] == member.email
    token = client._credentials["HTTP_AUTHORIZE"]
    wrong_header = APIClient()
    wrong_header.credentials(HTTP_AUTHORIZATION=token)
    assert wrong_header.get("/users/me/").status_code == 401


def test_update_profile(login, member):
    client = login(member)
    response = client.patch(
        "/users/me/", {"first_name": "Bob", "is_staff": True}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["first_name"] == "Bob"
    assert response.json()["is_staff"] is False
    put = client.put(
        "/users/me/",
        {"email": member.email, "first_name": "Rob", "last_name": "Ray"},
        format="json",
    )
    assert put.status_code == 200
    assert put.json()["last_name"] == "Ray"


def test_password_is_not_changed_through_profile(login, api, member):
    client = login(member)
    response = client.patch(
        "/users/me/", {"password": "An0ther-Pass-7788"}, format="json"
    )
    assert response.status_code == 200
    assert "password" not in response.json()
    still_old = api.post(
        "/users/token/", {"email": member.email, "password": PASSWORD}, format="json"
    )
    assert still_old.status_code == 200


def test_email_is_unique_ignoring_case(api, member):
    upper = member.email.upper()
    response = api.post(
        "/users/", {"email": upper, "password": PASSWORD}, format="json"
    )
    assert response.status_code == 400
    assert get_user_model().objects.filter(email__iexact=member.email).count() == 1


def test_email_is_stored_in_lowercase(api):
    response = api.post(
        "/users/",
        {"email": "Mixed.Case@Example.TEST", "password": PASSWORD},
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["email"] == "mixed.case@example.test"
    assert get_user_model().objects.filter(email="mixed.case@example.test").exists()


def test_login_ignores_email_case(api, member):
    response = api.post(
        "/users/token/",
        {"email": member.email.upper(), "password": PASSWORD},
        format="json",
    )
    assert response.status_code == 200


def test_profile_email_cannot_take_another_users_email_in_other_case(
    login, member, other_member
):
    client = login(member)
    response = client.patch(
        "/users/me/", {"email": other_member.email.upper()}, format="json"
    )
    assert response.status_code == 400


def test_database_rejects_case_variant_of_existing_email(member):
    with pytest.raises(IntegrityError), transaction.atomic():
        get_user_model().objects.create_user(
            email=member.email.upper(), password=PASSWORD
        )
