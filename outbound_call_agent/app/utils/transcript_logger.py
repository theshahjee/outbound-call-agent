"""
app/utils/transcript_logger.py
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Optional
import tempfile
import os


class TranscriptLogger:
    def __init__(self, call_sid: str, customer_name: str = "Unknown"):
        self.call_sid = call_sid
        self.customer_name = customer_name
        self.transcript = []
        self.start_time = datetime.now()

        # Create temporary files
        timestamp = self.start_time.strftime("%Y%m%d_%H%M%S")
        self.temp_txt = tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            suffix='.txt',
            prefix=f'call_{timestamp}_{call_sid}_',
            delete=False
        )
        self.temp_json = tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            suffix='.json',
            prefix=f'call_{timestamp}_{call_sid}_',
            delete=False
        )

        self.filename = self.temp_txt.name
        self.json_filename = self.temp_json.name

        # Write header
        self._write_header()

    def _write_header(self):
        """Write call header information."""
        header = f"""
{'=' * 80}
CALL TRANSCRIPT
{'=' * 80}
Call SID: {self.call_sid}
Customer: {self.customer_name}
Start Time: {self.start_time.strftime("%Y-%m-%d %H:%M:%S")}
{'=' * 80}

"""
        with open(self.filename, 'w', encoding='utf-8') as f:
            f.write(header)

    def log_user(self, text: str, timestamp: datetime = None):
        """Log user utterance."""
        if timestamp is None:
            timestamp = datetime.now()

        entry = {
            "timestamp": timestamp.isoformat(),
            "speaker": "USER",
            "text": text
        }
        self.transcript.append(entry)

        # Write to file immediately
        time_str = timestamp.strftime("%H:%M:%S")
        line = f"[{time_str}] USER: {text}\n"
        with open(self.filename, 'a', encoding='utf-8') as f:
            f.write(line)

        print(f"👤 USER: {text}")

    def log_assistant(self, text: str, timestamp: datetime = None):
        """Log assistant utterance."""
        if timestamp is None:
            timestamp = datetime.now()

        entry = {
            "timestamp": timestamp.isoformat(),
            "speaker": "ASSISTANT",
            "text": text
        }
        self.transcript.append(entry)

        # Write to file immediately
        time_str = timestamp.strftime("%H:%M:%S")
        line = f"[{time_str}] ASSISTANT: {text}\n"
        with open(self.filename, 'a', encoding='utf-8') as f:
            f.write(line)

        print(f"🤖 ASSISTANT: {text}")

    def log_event(self, event: str, details: str = ""):
        """Log system event (e.g., function calls, interruptions)."""
        timestamp = datetime.now()
        entry = {
            "timestamp": timestamp.isoformat(),
            "speaker": "SYSTEM",
            "event": event,
            "details": details
        }
        self.transcript.append(entry)

        # Write to file
        time_str = timestamp.strftime("%H:%M:%S")
        line = f"[{time_str}] SYSTEM: {event}"
        if details:
            line += f" - {details}"
        line += "\n"

        with open(self.filename, 'a', encoding='utf-8') as f:
            f.write(line)

        print(f"⚙️ {event}: {details}")

    def finalize(self, call_duration: float = None, outcome: str = "completed", db_session = None):
        """Finalize transcript with summary and save JSON, then upload to S3 and database."""
        end_time = datetime.now()
        if call_duration is None:
            call_duration = (end_time - self.start_time).total_seconds()

        # Write footer to text file
        footer = f"""
{'=' * 80}
CALL SUMMARY
{'=' * 80}
End Time: {end_time.strftime("%Y-%m-%d %H:%M:%S")}
Duration: {int(call_duration // 60)}m {int(call_duration % 60)}s
Outcome: {outcome}
Total Exchanges: {len([e for e in self.transcript if e['speaker'] in ['USER', 'ASSISTANT']])}
{'=' * 80}
"""
        with open(self.filename, 'a', encoding='utf-8') as f:
            f.write(footer)

        # Save JSON version with full metadata
        json_data = {
            "call_sid": self.call_sid,
            "customer_name": self.customer_name,
            "start_time": self.start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "duration_seconds": call_duration,
            "outcome": outcome,
            "transcript": self.transcript
        }

        with open(self.json_filename, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, indent=2, ensure_ascii=False)

        print(f"📄 Transcript saved locally:")
        print(f"   Text: {self.filename}")
        print(f"   JSON: {self.json_filename}")

        # Upload to S3 and save to database
        self._upload_to_s3(db_session)

    def _upload_to_s3(self, db_session=None):
        """Upload transcript files to S3 and save URL to database, then clean up temp files"""
        try:
            from app.services.s3_service import get_s3_service

            s3_service = get_s3_service()

            # Upload text transcript
            txt_success = s3_service.upload_transcript(
                str(self.filename),
                self.call_sid
            )

            if txt_success:
                print(f"☁️ Transcript uploaded to S3 successfully")

                # Save transcript URL to database if session provided
                if db_session:
                    try:
                        import asyncio
                        from app.services.lead_service import LeadService

                        # Construct S3 key
                        file_name = Path(self.filename).name
                        s3_key = f"transcripts/{self.call_sid}/{file_name}"

                        # Read transcript text
                        with open(self.filename, 'r', encoding='utf-8') as f:
                            transcript_text = f.read()

                        # Update lead with transcript information
                        lead_service = LeadService(db_session)

                        # Run async update
                        async def update_transcript():
                            await lead_service.update_lead(self.call_sid, {
                                "transcript_url": s3_key,
                                "transcript_text": transcript_text
                            })

                        # Execute the async function
                        loop = asyncio.get_event_loop()
                        if loop.is_running():
                            # If loop is running, create a task
                            asyncio.create_task(update_transcript())
                        else:
                            # If no loop, run it
                            asyncio.run(update_transcript())

                        print(f"✅ Transcript URL saved to database")
                    except Exception as db_error:
                        print(f"⚠️ Error saving transcript to database: {db_error}")
            else:
                print(f"⚠️ Failed to upload transcript to S3")

        except Exception as e:
            print(f"⚠️ Error uploading to S3: {e}")
        finally:
            # Clean up temporary files
            try:
                if os.path.exists(self.filename):
                    os.unlink(self.filename)
                if os.path.exists(self.json_filename):
                    os.unlink(self.json_filename)
                print(f"🧹 Temporary files cleaned up")
            except Exception as cleanup_error:
                print(f"⚠️ Error cleaning up temp files: {cleanup_error}")