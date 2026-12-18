"""In-memory call state and the per-customer prompt."""
from app.core import call_state
from app.core.prompt import build_customer_prompt
from app.constants.vapi_functions import VAPI_FUNCTIONS


def test_call_metadata_lifecycle():
    call_state.save_call_metadata("CA1", "Jane", "+447700900123", "1 High St")
    assert call_state.get_call_metadata()["status"] == "active"
    assert "end_time" not in call_state.get_call_metadata()

    call_state.update_call_status("in_progress")
    assert "end_time" not in call_state.get_call_metadata()

    call_state.update_call_status("completed")
    meta = call_state.get_call_metadata()
    assert meta["status"] == "completed"
    assert call_state.get_call_duration() == (meta["end_time"] - meta["start_time"]).total_seconds()

    call_state.clear_call_metadata()
    assert call_state.get_call_metadata() == {}
    assert call_state.get_call_duration() is None


def test_get_call_metadata_returns_a_copy():
    call_state.save_call_metadata("CA2", "Jane", "1", "x")
    call_state.get_call_metadata()["status"] = "tampered"
    assert call_state.get_call_metadata()["status"] == "active"


def test_call_sid_save_and_clear():
    call_state.save_call_sid("CA3")
    assert call_state.get_call_sid() == "CA3"
    call_state.clear_call_sid()
    assert call_state.get_call_sid() is None


def test_customer_prompt_includes_known_household_details():
    prompt = build_customer_prompt(
        "Jane Doe", "+447700900123", "1 High St", benefits="Universal Credit", property_type="flat"
    )
    assert "Customer Name: Jane Doe" in prompt
    assert "Benefits: Universal Credit" in prompt
    assert "Property type: flat" in prompt
    assert "Boiler age" not in prompt


def test_customer_prompt_without_extra_details():
    prompt = build_customer_prompt("Jane", "1", "x")
    assert "No extra household info provided." in prompt


def test_vapi_function_names_match_webhook_handlers():
    # /vapi/function-call only handles these names; any other tool the assistant
    # is given would come back as "Unknown function".
    names = {f["name"] for f in VAPI_FUNCTIONS}
    assert names == {"save_customer_info", "save_eligibility", "save_survey_info", "end_call"}
