"""Lead qualification rules and lead persistence."""
import pytest

from app.database.models import Lead
from app.services.lead_service import LeadService


@pytest.mark.parametrize(
    "has_benefits, boiler_over_10, expected",
    [
        (None, None, "pending"),
        (True, None, "pending"),
        (None, True, "pending"),
        (False, None, "pending"),
        (True, True, "eligible"),
        (False, True, "not_eligible"),
        (True, False, "not_eligible"),
        (False, False, "not_eligible"),
    ],
)
def test_calculate_eligibility(has_benefits, boiler_over_10, expected):
    lead = Lead(has_benefits=has_benefits, boiler_age_over_10=boiler_over_10)
    assert LeadService(db=None)._calculate_eligibility(lead) == expected


async def test_create_lead_is_idempotent(async_session):
    service = LeadService(async_session)
    first = await service.create_lead("CA1")
    second = await service.create_lead("CA1")
    assert first.id == second.id


async def test_update_lead_creates_missing_lead_and_skips_none_and_unknown_keys(async_session):
    service = LeadService(async_session)
    lead = await service.update_lead(
        "CA2", {"full_name": "Jane Doe", "phone": None, "not_a_column": "x"}
    )
    assert lead.call_sid == "CA2"
    assert lead.full_name == "Jane Doe"
    assert lead.phone is None
    assert not hasattr(lead, "not_a_column")


async def test_save_eligibility_recalculates_status_as_answers_arrive(async_session):
    service = LeadService(async_session)
    await service.create_lead("CA3")

    lead = await service.save_eligibility_data("CA3", has_benefits=True)
    assert lead.eligibility_status == "pending"

    lead = await service.save_eligibility_data("CA3", boiler_age_over_10=True, property_type="house")
    assert lead.eligibility_status == "eligible"
    assert lead.has_benefits is True  # earlier answer kept
    assert lead.property_type == "house"


async def test_save_customer_info_ignores_empty_strings(async_session):
    service = LeadService(async_session)
    await service.save_customer_info("CA4", full_name="Jane", email="")
    lead = await service.get_lead_by_call_sid("CA4")
    assert lead.full_name == "Jane"
    assert lead.email is None


async def test_update_call_status_records_reason_and_timestamp(async_session):
    service = LeadService(async_session)
    lead = await service.update_call_status("CA5", "busy", reason="line busy")
    assert lead.call_status == "busy"
    assert lead.call_status_reason == "line busy"
    assert lead.call_status_updated_at is not None


async def test_eligible_and_outcome_queries(async_session):
    service = LeadService(async_session)
    await service.save_eligibility_data("A", has_benefits=True, boiler_age_over_10=True)
    await service.save_eligibility_data("B", has_benefits=False, boiler_age_over_10=True)
    await service.finalize_lead("B", "user_declined", call_duration=12)

    eligible = await service.get_eligible_leads()
    assert [lead.call_sid for lead in eligible] == ["A"]

    declined = await service.get_leads_by_outcome("user_declined")
    assert [(lead.call_sid, lead.call_duration) for lead in declined] == [("B", 12)]
