"""Read APIs for leads and the contacts CRUD API."""
import uuid

import pytest

from app.database.models import Contact, Lead


@pytest.fixture
def seeded_leads(sync_session):
    with sync_session() as s:
        s.add_all(
            [
                Lead(call_sid="A", full_name="Ann", eligibility_status="eligible", call_outcome="completed"),
                Lead(call_sid="B", full_name="Ben", eligibility_status="not_eligible", call_outcome="user_declined"),
            ]
        )
        s.commit()


def test_list_leads(client, seeded_leads):
    resp = client.get("/leads/")
    assert resp.status_code == 200
    assert {lead["call_sid"] for lead in resp.json()} == {"A", "B"}


def test_list_leads_filtered_by_outcome(client, seeded_leads):
    resp = client.get("/leads/", params={"outcome": "user_declined"})
    assert [lead["full_name"] for lead in resp.json()] == ["Ben"]


def test_eligible_leads(client, seeded_leads):
    body = client.get("/leads/eligible").json()
    assert body["count"] == 1
    assert body["leads"][0]["call_sid"] == "A"


@pytest.fixture
def contact_id(sync_session):
    cid = uuid.uuid4()
    with sync_session() as s:
        s.add(Contact(id=cid, full_name="Jane Doe", email="jane@example.com"))
        s.commit()
    return str(cid)


def test_get_contact(client, contact_id):
    resp = client.get(f"/contacts/{contact_id}")
    assert resp.status_code == 200
    assert resp.json()["full_name"] == "Jane Doe"


@pytest.mark.parametrize("bad_id", ["not-a-uuid", str(uuid.uuid4())])
def test_get_contact_not_found(client, bad_id):
    assert client.get(f"/contacts/{bad_id}").status_code == 404


def test_update_contact(client, contact_id):
    resp = client.put(f"/contacts/{contact_id}", json={"mobile_phone": "+447700900123"})
    assert resp.status_code == 200
    assert resp.json()["mobile_phone"] == "+447700900123"


def test_update_contact_rejects_invalid_email(client, contact_id):
    assert client.put(f"/contacts/{contact_id}", json={"email": "nope"}).status_code == 422


def test_soft_delete_hides_contact(client, contact_id, sync_session):
    assert client.delete(f"/contacts/{contact_id}").status_code == 204
    assert client.get(f"/contacts/{contact_id}").status_code == 404
    assert client.get("/contacts/").json() == []
    with sync_session() as s:
        assert s.get(Contact, uuid.UUID(contact_id)).deleted_at is not None


@pytest.mark.xfail(
    strict=True,
    raises=TypeError,
    reason="Known bug: ContactCreate has a `state` field but the Contact model has no `state` column",
)
def test_create_contact(client):
    resp = client.post("/contacts/", json={"full_name": "New Person", "email": None})
    assert resp.status_code == 201
