"""
Enhanced call state management with metadata tracking.
"""
from datetime import datetime
from typing import Optional, Dict

# Store current active call
current_call_sid: Optional[str] = None
current_call_metadata: Dict = {}


def save_call_sid(sid: str):
    """Save the active call SID."""
    global current_call_sid
    current_call_sid = sid
    print(f"💾 Saved call SID: {sid}")


def get_call_sid() -> Optional[str]:
    """Get the current active call SID."""
    return current_call_sid


def save_call_metadata(sid: str, customer_name: str, phone: str, address: str):
    """Save call metadata for logging and tracking."""
    global current_call_metadata
    current_call_metadata = {
        "sid": sid,
        "customer_name": customer_name,
        "phone": phone,
        "address": address,
        "start_time": datetime.now(),
        "status": "active"
    }
    print(f"📊 Saved metadata for call {sid}")


def get_call_metadata() -> Dict:
    """Get current call metadata."""
    return current_call_metadata.copy()


def update_call_status(status: str):
    """Update the status of the current call."""
    global current_call_metadata
    if current_call_metadata:
        current_call_metadata["status"] = status
        if status in ["completed", "failed"]:
            current_call_metadata["end_time"] = datetime.now()
        print(f"🔄 Updated call status: {status}")


def clear_call_sid():
    """Clear the current call SID."""
    global current_call_sid
    current_call_sid = None
    print("🗑️ Cleared call SID")


def clear_call_metadata():
    """Clear call metadata (call for cleanup after call ends)."""
    global current_call_metadata
    current_call_metadata = {}
    print("🗑️ Cleared call metadata")


def get_call_duration() -> Optional[float]:
    """Get the duration of the current call in seconds."""
    if not current_call_metadata or "start_time" not in current_call_metadata:
        return None

    start = current_call_metadata["start_time"]
    end = current_call_metadata.get("end_time", datetime.now())
    return (end - start).total_seconds()