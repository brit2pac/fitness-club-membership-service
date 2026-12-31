import pytest
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Pass-9421"  # совпадает с conftest.py
NEW_PASSWORD = "An0ther-Pass-7788"


def token_status(client, email, password):
    return client.post(
        "/users/token/", {"email": email, "password": password}, format="json"
    ).status_code


def uid_and_token(message):
    lines = dict(line.split(": ", 1) for line in message.body.splitlines()[:2])
    return lines["uid"], lines["token"]


# --- смена пароля: POST /users/me/password/ ---------------------------------


def test_change_password(login, api, member):
    response = login(member).post(
        "/users/me/password/",
        {"old_password": PASSWORD, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 204
    assert token_status(api, member.email, PASSWORD) == 401
    assert token_status(api, member.email, NEW_PASSWORD) == 200


def test_change_password_rejects_wrong_old_password(login, api, member):
    response = login(member).post(
        "/users/me/password/",
        {"old_password": "Wrong-Pass-0000", "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 400
    assert "old_password" in response.json()
    assert token_status(api, member.email, PASSWORD) == 200


def test_change_password_rejects_weak_new_password(login, api, member):
    response = login(member).post(
        "/users/me/password/",
        {"old_password": PASSWORD, "new_password": "12345678"},
        format="json",
    )
    assert response.status_code == 400
    assert "new_password" in response.json()
    assert token_status(api, member.email, PASSWORD) == 200


def test_change_password_requires_both_fields(login, member):
    response = login(member).post(
        "/users/me/password/", {"new_password": NEW_PASSWORD}, format="json"
    )
    assert response.status_code == 400


def test_change_password_requires_token(api):
    response = api.post(
        "/users/me/password/",
        {"old_password": PASSWORD, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 401


# --- восстановление пароля ---------------------------------------------------


def test_reset_request_sends_email(api, member, mailoutbox):
    response = api.post(
        "/users/password-reset/", {"email": member.email}, format="json"
    )
    assert response.status_code == 200
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == [member.email]
    uid, token = uid_and_token(mailoutbox[0])
    assert uid and token


def test_reset_request_is_the_same_for_unknown_email(api, member, mailoutbox):
    known = api.post("/users/password-reset/", {"email": member.email}, format="json")
    unknown = api.post(
        "/users/password-reset/", {"email": "nobody@example.test"}, format="json"
    )
    assert unknown.status_code == known.status_code == 200
    assert unknown.json() == known.json()
    assert len(mailoutbox) == 1  # письмо ушло только существующему адресу


def test_reset_request_ignores_email_case(api, member, mailoutbox):
    api.post("/users/password-reset/", {"email": member.email.upper()}, format="json")
    assert len(mailoutbox) == 1


def test_reset_request_skips_inactive_user(api, member, mailoutbox):
    member.is_active = False
    member.save()
    response = api.post(
        "/users/password-reset/", {"email": member.email}, format="json"
    )
    assert response.status_code == 200
    assert mailoutbox == []


def test_reset_request_requires_valid_email(api):
    response = api.post(
        "/users/password-reset/", {"email": "not-an-email"}, format="json"
    )
    assert response.status_code == 400


def test_reset_confirm_happy_path(api, member, mailoutbox):
    api.post("/users/password-reset/", {"email": member.email}, format="json")
    uid, token = uid_and_token(mailoutbox[0])
    response = api.post(
        "/users/password-reset/confirm/",
        {"uid": uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 200
    assert token_status(api, member.email, PASSWORD) == 401
    assert token_status(api, member.email, NEW_PASSWORD) == 200


def test_reset_token_cannot_be_used_twice(api, member, mailoutbox):
    api.post("/users/password-reset/", {"email": member.email}, format="json")
    uid, token = uid_and_token(mailoutbox[0])
    payload = {"uid": uid, "token": token, "new_password": NEW_PASSWORD}
    assert (
        api.post("/users/password-reset/confirm/", payload, format="json").status_code
        == 200
    )
    again = {**payload, "new_password": "Third-Pass-5566-x"}
    assert (
        api.post("/users/password-reset/confirm/", again, format="json").status_code
        == 400
    )
    assert token_status(api, member.email, NEW_PASSWORD) == 200


def test_reset_confirm_rejects_invalid_token(api, member, mailoutbox):
    api.post("/users/password-reset/", {"email": member.email}, format="json")
    uid, _ = uid_and_token(mailoutbox[0])
    response = api.post(
        "/users/password-reset/confirm/",
        {"uid": uid, "token": "bad-token", "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 400
    assert token_status(api, member.email, PASSWORD) == 200


def test_reset_confirm_rejects_expired_token(api, member, mailoutbox, settings):
    api.post("/users/password-reset/", {"email": member.email}, format="json")
    uid, token = uid_and_token(mailoutbox[0])
    settings.PASSWORD_RESET_TIMEOUT = -1  # срок действия уже истёк
    response = api.post(
        "/users/password-reset/confirm/",
        {"uid": uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 400
    assert token_status(api, member.email, PASSWORD) == 200


@pytest.mark.parametrize(
    "uid", ["!!!", "abc", "MTAwMDA"]
)  # мусор, не число, нет такого id
def test_reset_confirm_rejects_invalid_uid(api, member, mailoutbox, uid):
    api.post("/users/password-reset/", {"email": member.email}, format="json")
    _, token = uid_and_token(mailoutbox[0])
    response = api.post(
        "/users/password-reset/confirm/",
        {"uid": uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 400


def test_reset_token_does_not_work_for_another_user(
    api, member, other_member, mailoutbox
):
    api.post("/users/password-reset/", {"email": member.email}, format="json")
    _, token = uid_and_token(mailoutbox[0])
    other_uid = urlsafe_base64_encode(force_bytes(other_member.pk))
    response = api.post(
        "/users/password-reset/confirm/",
        {"uid": other_uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 400
    assert token_status(api, other_member.email, PASSWORD) == 200


def test_reset_confirm_rejects_weak_password(api, member, mailoutbox):
    api.post("/users/password-reset/", {"email": member.email}, format="json")
    uid, token = uid_and_token(mailoutbox[0])
    response = api.post(
        "/users/password-reset/confirm/",
        {"uid": uid, "token": token, "new_password": "12345678"},
        format="json",
    )
    assert response.status_code == 400
    assert token_status(api, member.email, PASSWORD) == 200
