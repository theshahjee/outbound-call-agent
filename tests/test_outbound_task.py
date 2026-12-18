"""The Celery beat task that dials pending contacts, with Twilio mocked."""
import uuid

import pytest

from app.database.models import Contact
from app.jobs import tasks


@pytest.fixture
def dialer(sync_session, monkeypatch):
    placed = []

    def fake_call(phone_number, record=False, recording_channels="mono"):
        placed.append(phone_number)
        return "CA1"

    monkeypatch.setattr(tasks, "SessionLocal", sync_session)
    monkeypatch.setattr(tasks, "test_dns_resolution", lambda: True)
    monkeypatch.setattr(tasks, "make_outbound_call_sync", fake_call)
    return placed


def add_contact(sync_session, **fields):
    cid = uuid.uuid4()
    with sync_session() as s:
        s.add(Contact(id=cid, full_name="Jane", address="1 High St", **fields))
        s.commit()
    return cid


def status_of(sync_session, cid):
    with sync_session() as s:
        return s.get(Contact, cid).call_status


@pytest.mark.parametrize(
    "stored, dialled",
    [
        ("07700900123", "+447700900123"),
        ("7700900123", "+447700900123"),
        ("+447700900123", "+447700900123"),
        (" 07700900123 ", "+447700900123"),
    ],
)
def test_dials_pending_contact_with_uk_prefix(sync_session, dialer, stored, dialled):
    cid = add_contact(sync_session, phone_number=stored, call_status="pending")

    tasks.start_outbound_calls()

    assert dialer == [dialled]
    assert status_of(sync_session, cid) == "completed"


def test_skips_completed_contacts(sync_session, dialer):
    add_contact(sync_session, phone_number="07700900123", call_status="completed")
    tasks.start_outbound_calls()
    assert dialer == []


def test_contact_missing_details_is_marked_failed_without_dialling(sync_session, dialer):
    cid = add_contact(sync_session, phone_number=None, call_status="pending")

    tasks.start_outbound_calls()

    assert dialer == []
    assert status_of(sync_session, cid) == "failed"


def test_twilio_error_marks_contact_failed(sync_session, dialer, monkeypatch):
    def broken_call(**kwargs):
        raise RuntimeError("twilio down")

    monkeypatch.setattr(tasks, "make_outbound_call_sync", broken_call)
    cid = add_contact(sync_session, phone_number="07700900123", call_status="pending")

    tasks.start_outbound_calls()

    assert status_of(sync_session, cid) == "failed"


def test_dns_failure_raises_so_celery_retries(dialer, monkeypatch):
    monkeypatch.setattr(tasks, "test_dns_resolution", lambda: False)
    with pytest.raises(tasks.ConnectionError):
        tasks.start_outbound_calls()
