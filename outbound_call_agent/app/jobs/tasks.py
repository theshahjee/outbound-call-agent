from celery import shared_task
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app.database.models.contacts import Contact
from app.services.twilio_service import make_outbound_call_sync
from app.core.prompt import build_customer_prompt
from app.core.config import SQLALCHEMY_DATABASE_URI
from datetime import datetime, timezone
import traceback
import time
import socket
from requests.exceptions import ConnectionError

# ✅ Convert async URL → sync for Celery
# Name psycopg2 explicitly: SQLAlchemy 2.1 defaults bare "postgresql://" to psycopg 3,
# which is not in requirements.txt.
sync_db_url = SQLALCHEMY_DATABASE_URI.replace("+asyncpg", "+psycopg2")
engine = create_engine(sync_db_url, echo=True, future=True)
SessionLocal = sessionmaker(bind=engine)

def test_dns_resolution(max_retries=3, delay=2):
    """
    Test DNS resolution for api.twilio.com before making calls.
    This helps detect and recover from DNS resolution issues in forked processes.
    """
    for attempt in range(max_retries):
        try:
            print(f"[DNS Test] Attempting to resolve api.twilio.com (attempt {attempt + 1}/{max_retries})...")
            socket.gethostbyname("api.twilio.com")
            print("[DNS Test] ✅ DNS resolution successful")
            return True
        except socket.gaierror as e:
            print(f"[DNS Test] ❌ DNS resolution failed: {e}")
            if attempt < max_retries - 1:
                print(f"[DNS Test] Retrying in {delay} seconds...")
                time.sleep(delay)
            else:
                print("[DNS Test] Max retries reached. DNS resolution failed.")
                return False
    return False

@shared_task(
    name="app.jobs.tasks.start_outbound_calls",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3
)
def start_outbound_calls(self):
    """
    Periodic Celery task to trigger outbound calls to contacts.
    Runs automatically as scheduled in celery.py
    Processes ONE call at a time and only picks contacts that haven't been completed.

    Includes automatic retry logic for network failures.
    """
    print("[Celery Task] Starting outbound calls task...")

    # Test DNS resolution before attempting calls
    if not test_dns_resolution():
        raise ConnectionError("DNS resolution failed for api.twilio.com - network connectivity issue")

    session = SessionLocal()
    try:
        print("Fetching incomplete contacts from DB...")
        # Only fetch contacts that are 'pending' or 'failed' (not 'completed' or 'in_progress')
        query = select(Contact).where(
            Contact.call_status.in_(['pending', 'failed'])
        ).limit(1)  # Process only ONE contact at a time

        contacts = session.execute(query).scalars().all()
        print(f"Found {len(contacts)} incomplete contacts to process.")

        if not contacts:
            print("No contacts to call at this time.")
            return

        for idx, contact in enumerate(contacts, start=1):
            print(f"➡️ [{idx}] Checking contact: {contact.full_name} | {contact.phone_number} | {contact.address}")

            if contact.phone_number and contact.full_name and contact.address:
                try:
                    # Ensure phone number has +44 prefix
                    phone_number = contact.phone_number.strip()
                    if not phone_number.startswith('+44'):
                        # Remove leading 0 if present before adding +44
                        if phone_number.startswith('0'):
                            phone_number = '+44' + phone_number[1:]
                        else:
                            phone_number = '+44' + phone_number
                        print(f"Added +44 prefix to phone number: {phone_number}")

                    # Mark as in_progress before making the call
                    contact.call_status = 'in_progress'
                    contact.last_call_attempt = datetime.now(timezone.utc)
                    session.commit()
                    print(f"Marked {contact.full_name} as in_progress")

                    prompt = build_customer_prompt(
                        contact.full_name,
                        phone_number,
                        contact.address
                    )
                    print(f"Prompt built for {contact.full_name}:\n{prompt}")
                    print(f"Initiating call to {phone_number}...")

                    # Enable recording with dual channels for better quality
                    call_sid = make_outbound_call_sync(
                        phone_number=phone_number,
                        record=True,
                        recording_channels='dual'
                    )
                    print(f"Call initiated with SID: {call_sid}, recording enabled")

                    # Mark as completed after successful call
                    contact.call_status = 'completed'
                    session.commit()
                    print(f"✅ Call triggered and marked as completed for {contact.full_name}")

                except ConnectionError as conn_err:
                    print(f"❌ Network/DNS error calling {contact.full_name}: {conn_err}")
                    traceback.print_exc()

                    # Reset to pending for network issues (will retry on next run)
                    contact.call_status = 'pending'
                    session.commit()
                    print(f"Reset {contact.full_name} to pending due to network error")

                    # Re-raise to trigger Celery's retry mechanism
                    raise

                except Exception as call_error:
                    print(f"❌ Error calling {contact.full_name}: {call_error}")
                    traceback.print_exc()

                    # Mark as failed so it can be retried later
                    contact.call_status = 'failed'
                    session.commit()
                    print(f"Marked {contact.full_name} as failed")
            else:
                print(f"⚠️ Skipping contact due to missing info: {contact.full_name}")
                # Mark as failed due to incomplete data
                contact.call_status = 'failed'
                session.commit()

    except Exception as e:
        print(f"[Celery Task Error]: {e}")
        traceback.print_exc()
    finally:
        session.close()
        print("[Celery Task] Session closed. Task complete.")
