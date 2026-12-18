"""How the Twilio call request is built, with the Twilio client mocked."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from twilio.base.exceptions import TwilioRestException

from app.core import call_state
from app.services import twilio_service


@pytest.fixture
def twilio_client(monkeypatch):
    fake = MagicMock()
    fake.calls.create.return_value = SimpleNamespace(sid="CA999", status="queued", direction="outbound-api")
    monkeypatch.setattr(twilio_service, "client", fake)
    return fake


async def test_outbound_call_streams_to_webhook_and_records(twilio_client):
    sid = await twilio_service.make_outbound_call("+447700900123", record=True)

    assert sid == "CA999"
    assert call_state.get_call_sid() == "CA999"
    params = twilio_client.calls.create.call_args.kwargs
    assert params["to"] == "+447700900123"
    assert params["from_"] == "+441000000000"
    assert '<Stream url="wss://test.local/calls/media-stream" />' in params["twiml"]
    assert params["status_callback"] == "https://test.local/calls/status-callback"
    assert params["record"] is True
    assert params["recording_channels"] == "dual"
    assert params["recording_status_callback"] == "https://test.local/calls/recording-callback"


async def test_outbound_call_without_recording_sends_no_record_params(twilio_client):
    await twilio_service.make_outbound_call("+447700900123", webhook_url="wss://other/ws")

    params = twilio_client.calls.create.call_args.kwargs
    assert "record" not in params
    assert 'url="wss://other/ws"' in params["twiml"]


async def test_outbound_call_requires_phone_number(twilio_client):
    with pytest.raises(ValueError):
        await twilio_service.make_outbound_call("")
    twilio_client.calls.create.assert_not_called()


async def test_twilio_invalid_number_error_is_made_readable(twilio_client):
    twilio_client.calls.create.side_effect = TwilioRestException(400, "uri", msg="bad", code=21201)

    with pytest.raises(Exception, match="Invalid 'To' phone number: \\+440000"):
        await twilio_service.make_outbound_call("+440000")
