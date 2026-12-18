"""Vapi call start, function-call webhook and event webhook."""
from app.api.routes import vapi as vapi_routes
from app.database.models import Lead


def function_call(name, call_id="vapi-call-1", **parameters):
    return {
        "message": {
            "type": "function-call",
            "functionCall": {"name": name, "parameters": parameters},
            "call": {"id": call_id},
        }
    }


def get_lead(sync_session, call_sid):
    with sync_session() as s:
        return s.query(Lead).filter_by(call_sid=call_sid).one()


class FakeVapi:
    def __init__(self):
        self.calls = []

    async def make_phone_call(self, phone_number, customer_name, metadata):
        self.calls.append((phone_number, customer_name, metadata))
        return {"id": "vapi-call-1"}


def test_start_call_places_call_and_creates_lead(client, sync_session, monkeypatch):
    fake = FakeVapi()
    monkeypatch.setattr(vapi_routes, "vapi_service", fake)

    resp = client.post(
        "/vapi/start-call",
        params={"customer_name": "Jane Doe", "phone": "+447700900123", "address": "1 High St"},
    )

    assert resp.status_code == 200
    assert resp.json()["call_id"] == "vapi-call-1"
    assert fake.calls[0][0] == "+447700900123"
    lead = get_lead(sync_session, "vapi-call-1")
    assert lead.call_status == "initiated"
    assert (lead.full_name, lead.phone, lead.address) == ("Jane Doe", "+447700900123", "1 High St")


def test_save_eligibility_function_marks_lead_eligible(client, sync_session):
    resp = client.post(
        "/vapi/function-call",
        json=function_call("save_eligibility", has_benefits=True, boiler_age_over_10=True),
    )

    assert resp.json()["result"]["status"] == "success"
    assert get_lead(sync_session, "vapi-call-1").eligibility_status == "eligible"


def test_save_customer_info_and_survey_functions(client, sync_session):
    client.post(
        "/vapi/function-call",
        json=function_call("save_customer_info", full_name="Jane", postcode="SW1A 1AA"),
    )
    client.post(
        "/vapi/function-call",
        json=function_call("save_survey_info", wants_survey=True, preferred_date="Monday", consent_given=True),
    )

    lead = get_lead(sync_session, "vapi-call-1")
    assert (lead.full_name, lead.postcode) == ("Jane", "SW1A 1AA")
    assert (lead.wants_survey, lead.preferred_date, lead.consent_given) == (True, "Monday", True)


def test_end_call_maps_reason_to_status_and_finalizes(client, sync_session):
    resp = client.post("/vapi/function-call", json=function_call("end_call", reason="user_declined"))

    assert resp.json()["result"]["status"] == "call_ending"
    lead = get_lead(sync_session, "vapi-call-1")
    assert lead.call_status == "declined"
    assert lead.call_outcome == "user_declined"


def test_unknown_function_returns_error_result(client):
    resp = client.post("/vapi/function-call", json=function_call("delete_everything"))
    assert resp.json()["result"] == {"status": "error", "message": "Unknown function: delete_everything"}


def test_function_call_without_call_id_is_rejected(client, sync_session):
    resp = client.post("/vapi/function-call", json=function_call("save_eligibility", call_id=None))
    assert resp.json()["error"] == "Missing required fields"
    with sync_session() as s:
        assert s.query(Lead).count() == 0


def test_status_update_webhook_maps_vapi_status(client, sync_session):
    client.post(
        "/vapi/webhook",
        json={"message": {"type": "status-update", "status": "in-progress", "call": {"id": "v2"}}},
    )
    assert get_lead(sync_session, "v2").call_status == "in_progress"


def test_end_of_call_report_stores_duration_in_whole_seconds(client, sync_session):
    client.post(
        "/vapi/webhook",
        json={"message": {"type": "end-of-call-report", "duration": 42.7, "call": {"id": "v3"}}},
    )
    assert get_lead(sync_session, "v3").call_duration == 42


def test_webhook_without_call_id_is_a_no_op(client, sync_session):
    resp = client.post("/vapi/webhook", json={"message": {"type": "status-update"}})
    assert resp.json() == {"status": "ok", "message": "No call ID in webhook"}
    with sync_session() as s:
        assert s.query(Lead).count() == 0
