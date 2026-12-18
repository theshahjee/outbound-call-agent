"""Twilio call start and the Twilio status / recording callbacks."""
from app.api.routes import calls as call_routes
from app.database.models import Lead


def get_lead(sync_session, call_sid):
    with sync_session() as s:
        return s.query(Lead).filter_by(call_sid=call_sid).one()


def test_start_call_creates_lead_and_returns_sid(client, sync_session, monkeypatch):
    placed = {}

    async def fake_call(phone, record=False, recording_channels="dual"):
        placed.update(phone=phone, record=record)
        return "CA100"

    monkeypatch.setattr(call_routes, "make_outbound_call", fake_call)

    resp = client.post(
        "/calls/start",
        params={"customer_name": "Jane", "phone": "+447700900123", "address": "1 High St"},
    )

    assert resp.status_code == 200
    assert resp.json()["sid"] == "CA100"
    assert placed == {"phone": "+447700900123", "record": True}
    assert get_lead(sync_session, "CA100").call_status == "initiated"
    assert "Jane" in call_routes.customer_data["CA100"]["prompt"]


def test_start_call_returns_500_when_twilio_fails(client, sync_session, monkeypatch):
    async def failing_call(*args, **kwargs):
        raise Exception("Invalid 'To' phone number")

    monkeypatch.setattr(call_routes, "make_outbound_call", failing_call)

    resp = client.post(
        "/calls/start", params={"customer_name": "Jane", "phone": "bad", "address": "x"}
    )

    assert resp.status_code == 500
    assert "Invalid 'To' phone number" in resp.json()["detail"]
    with sync_session() as s:
        assert s.query(Lead).count() == 0


def test_status_callback_maps_status_and_builds_reason(client, sync_session):
    resp = client.post(
        "/calls/status-callback",
        data={
            "CallSid": "CA200",
            "CallStatus": "no-answer",
            "To": "+447700900123",
            "ErrorCode": "30008",
            "ErrorMessage": "Unknown error",
        },
    )

    assert resp.json()["status"] == "success"
    lead = get_lead(sync_session, "CA200")
    assert lead.call_status == "no_answer"
    assert lead.call_status_reason == (
        "Customer did not answer - Number: +447700900123 - Error 30008: Unknown error"
    )
    assert lead.phone == "+447700900123"


def test_status_callback_completed_stores_duration(client, sync_session):
    client.post(
        "/calls/status-callback",
        data={"CallSid": "CA201", "CallStatus": "completed", "CallDuration": "95"},
    )
    lead = get_lead(sync_session, "CA201")
    assert (lead.call_status, lead.call_duration) == ("completed", 95)


def test_status_callback_requires_call_sid(client):
    assert client.post("/calls/status-callback", data={"CallStatus": "ringing"}).status_code == 422


class FakeRecordingService:
    def __init__(self, ok=True):
        self.ok = ok
        self.processed = []

    async def process_recording(self, recording_sid, call_sid, format, upload_to_s3):
        self.processed.append((recording_sid, call_sid))
        return self.ok


def recording_form(status="completed"):
    return {
        "CallSid": "CA300",
        "RecordingSid": "RE1",
        "RecordingUrl": "https://api.twilio.com/rec/RE1",
        "RecordingStatus": status,
        "RecordingDuration": "61",
    }


def test_recording_callback_uploads_and_saves_s3_key(client, sync_session, monkeypatch):
    fake = FakeRecordingService()
    monkeypatch.setattr(call_routes, "get_recording_service", lambda: fake)

    resp = client.post("/calls/recording-callback", data=recording_form())

    assert resp.json()["status"] == "success"
    assert fake.processed == [("RE1", "CA300")]
    lead = get_lead(sync_session, "CA300")
    assert lead.recording_url == "recordings/CA300/recording_CA300_RE1.wav"
    assert (lead.recording_sid, lead.call_duration) == ("RE1", 61)


def test_recording_callback_ignores_unfinished_recordings(client, sync_session, monkeypatch):
    fake = FakeRecordingService()
    monkeypatch.setattr(call_routes, "get_recording_service", lambda: fake)

    resp = client.post("/calls/recording-callback", data=recording_form(status="in-progress"))

    assert resp.json()["status"] == "pending"
    assert fake.processed == []


def test_recording_callback_reports_upload_failure(client, sync_session, monkeypatch):
    monkeypatch.setattr(call_routes, "get_recording_service", lambda: FakeRecordingService(ok=False))

    resp = client.post("/calls/recording-callback", data=recording_form())

    assert resp.json()["status"] == "error"
    with sync_session() as s:
        assert s.query(Lead).count() == 0
