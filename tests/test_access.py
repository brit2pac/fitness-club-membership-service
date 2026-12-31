from unittest.mock import patch

import pytest

pytestmark = pytest.mark.django_db


def test_anonymous_is_rejected(api, membership):
    assert api.get("/memberships/").status_code == 401
    assert api.get(f"/memberships/{membership.pk}/").status_code == 401
    assert api.get("/plans/").status_code == 401
    assert api.get("/payments/cancel/").status_code == 200  # переход из Stripe


def test_user_sees_only_own_memberships(login, member, other_member, membership):
    own = login(member).get("/memberships/").json()["results"]
    assert [item["id"] for item in own] == [membership.pk]
    other = login(other_member)
    assert other.get("/memberships/").json()["results"] == []
    assert other.get(f"/memberships/{membership.pk}/").status_code == 404


def test_member_id_filter_is_admin_only(login, admin_member, other_member, membership):
    user_client = login(other_member)
    # для обычного пользователя фильтр игнорируется и чужое не показывается
    response = user_client.get("/memberships/", {"member_id": membership.member_id})
    assert response.json()["results"] == []
    admin_client = login(admin_member)
    found = admin_client.get("/memberships/", {"member_id": membership.member_id})
    assert [item["id"] for item in found.json()["results"]] == [membership.pk]
    empty = admin_client.get("/memberships/", {"member_id": other_member.pk})
    assert empty.json()["results"] == []


def test_invalid_filters_return_400(login, member):
    client = login(member)
    assert client.get("/memberships/", {"from": "abc"}).status_code == 400
    assert client.get("/memberships/", {"status": "nope"}).status_code == 400


def test_auto_renew_filter(login, member, membership):
    client = login(member)
    false_list = client.get("/memberships/", {"auto_renew": "false"}).json()
    assert len(false_list["results"]) == 1
    assert client.get("/memberships/", {"auto_renew": "true"}).json()["results"] == []


def test_actions_on_foreign_membership_return_404(
    login, other_member, membership, plans
):
    client = login(other_member)
    base = f"/memberships/{membership.pk}"
    urls = [
        f"{base}/resume/",
        f"{base}/cancel/",
        f"{base}/freeze/?from=2026-01-05&to=2026-01-10",
        f"{base}/upgrade/?plan_id={plans[1].pk}",
    ]
    for url in urls:
        assert client.post(url).status_code == 404


def test_user_can_cancel_own_membership(login, member, membership):
    with patch("memberships.services.notify.delay"):
        response = login(member).post(f"/memberships/{membership.pk}/cancel/")
    assert response.status_code == 200
    assert response.json()["status"] == "EXPIRED"


def test_purchase_for_self_and_for_other(login, member, other_member, plans):
    client = login(member)
    with patch("memberships.services.notify.delay"):
        forbidden = client.post(
            "/memberships/",
            {"member_id": other_member.pk, "plan_id": plans[0].pk},
            format="json",
        )
        created = client.post("/memberships/", {"plan_id": plans[0].pk}, format="json")
    assert forbidden.status_code == 403
    assert created.status_code == 201
    assert created.json()["member"] == member.pk


def test_admin_can_buy_for_member(login, admin_member, member, plans):
    with patch("memberships.services.notify.delay"):
        response = login(admin_member).post(
            "/memberships/",
            {"member_id": member.pk, "plan_id": plans[0].pk},
            format="json",
        )
    assert response.status_code == 201
    assert response.json()["member"] == member.pk


def test_plans_write_is_admin_only(login, member, admin_member, plans):
    payload = {
        "name": "Standard",
        "code": "standard",
        "duration_days": 30,
        "price": "45.00",
        "tier": "STANDARD",
    }
    user_client = login(member)
    assert user_client.get("/plans/").status_code == 200
    assert user_client.post("/plans/", payload, format="json").status_code == 403
    assert (
        login(admin_member).post("/plans/", payload, format="json").status_code == 201
    )


def test_manual_extension_is_admin_only(login, member, admin_member, membership):
    url = f"/memberships/{membership.pk}/extend/"
    assert login(member).post(url, {}, format="json").status_code == 403
    admin_client = login(admin_member)
    assert admin_client.post(url).status_code == 400  # нет параметра days
    with patch("memberships.services.notify.delay"):
        response = admin_client.post(url + "?days=10")
    assert response.status_code == 200
    assert response.json()["end_date"] == "2026-02-10"


def test_admin_site_requires_staff(client, member, admin_member):
    assert client.get("/admin/").status_code == 302  # перенаправление на вход
    client.force_login(member)
    assert client.get("/admin/").status_code == 302  # не сотрудник
    client.force_login(admin_member)
    assert client.get("/admin/").status_code == 200
    assert client.get("/admin/memberships/membership/").status_code == 200
    assert client.get("/admin/users/user/").status_code == 200
    assert client.get("/admin/users/user/add/").status_code == 200
