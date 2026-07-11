import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
# config.py lives in app/core/, so we look for a .env in the package dir and
# fall back to the project root.
config_dir = Path(__file__).resolve().parent
env_paths = [
    config_dir.parent.parent / '.env',  # outbound_call_agent/.env
    config_dir.parent.parent.parent / '.env',  # project root .env
]

env_loaded = False
for env_path in env_paths:
    if env_path.exists():
        print(f"Loading .env from: {env_path}")
        load_dotenv(env_path, override=True)
        env_loaded = True
        break

if not env_loaded:
    print("⚠️ Warning: No .env file found, trying to load from environment")
    load_dotenv()

# Database Configuration
POSTGRES_USER = os.getenv('POSTGRES_USER')
POSTGRES_PASSWORD = os.getenv('POSTGRES_PASSWORD')
POSTGRES_DB = os.getenv('POSTGRES_DB')
POSTGRES_HOST = os.getenv('POSTGRES_HOST')
POSTGRES_PORT = os.getenv('POSTGRES_PORT')

SQLALCHEMY_DATABASE_URI = f"postgresql+asyncpg://{POSTGRES_USER}:" \
                          f"{POSTGRES_PASSWORD}@" \
                          f"{POSTGRES_HOST}:" \
                          f"{POSTGRES_PORT}/" \
                          f"{POSTGRES_DB}"

# Twilio Configuration
TWILIO_ACCOUNT_SID = os.getenv('TWILIO_ACCOUNT_SID')
TWILIO_AUTH_TOKEN = os.getenv('TWILIO_AUTH_TOKEN')
PHONE_NUMBER_FROM = os.getenv('PHONE_NUMBER_FROM')
WEBHOOK_URL = os.getenv('WEBHOOK_URL')
DOMAIN = os.getenv('DOMAIN', '')

# Construct callback URLs from domain
if DOMAIN:
    # Remove trailing slash if present
    domain_clean = DOMAIN.rstrip('/')
    # Convert wss:// to https:// for HTTP callbacks
    if domain_clean.startswith('wss://'):
        domain_clean = domain_clean.replace('wss://', 'https://')
    elif domain_clean.startswith('ws://'):
        domain_clean = domain_clean.replace('ws://', 'http://')
    RECORDING_CALLBACK_URL = f"{domain_clean}/calls/recording-callback"
    STATUS_CALLBACK_URL = f"{domain_clean}/calls/status-callback"
else:
    RECORDING_CALLBACK_URL = None
    STATUS_CALLBACK_URL = None

# Validate Twilio credentials
if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN:
    print("⚠️ WARNING: Twilio credentials not found in environment variables!")
    print(f"   TWILIO_ACCOUNT_SID: {'SET' if TWILIO_ACCOUNT_SID else 'NOT SET'}")
    print(f"   TWILIO_AUTH_TOKEN: {'SET' if TWILIO_AUTH_TOKEN else 'NOT SET'}")
elif TWILIO_ACCOUNT_SID == 'your_twilio_account_sid' or TWILIO_AUTH_TOKEN == 'your_twilio_auth_token':
    print("⚠️ WARNING: Twilio credentials are still set to placeholder values!")
    print("   Please update your .env file with real Twilio credentials")
else:
    print(f"✅ Twilio credentials loaded: {TWILIO_ACCOUNT_SID[:15]}...")

# OpenAI Configuration
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
TEMPERATURE = float(os.getenv("TEMPERATURE", 0.8))
VOICE = os.getenv("VOICE", "alloy")

# Voice Provider Configuration
# Options: 'openai', 'polly', 'elevenlabs'
VOICE_PROVIDER = os.getenv('VOICE_PROVIDER', 'polly').lower()

# ElevenLabs Configuration
ELEVENLABS_API_KEY = os.getenv('ELEVENLABS_API_KEY')
ELEVENLABS_VOICE_ID = os.getenv('ELEVENLABS_VOICE_ID')  # An ElevenLabs voice ID

# Vapi Configuration
VAPI_API_KEY = os.getenv('VAPI_API_KEY')  # Set this in your .env file
VAPI_PHONE_NUMBER_ID = os.getenv('VAPI_PHONE_NUMBER_ID')  # Your Vapi phone number ID
VAPI_ASSISTANT_ID = os.getenv('VAPI_ASSISTANT_ID')  # Your Vapi assistant ID
VAPI_ORG_ID = os.getenv('VAPI_ORG_ID')  # Your Vapi organization ID

# Amazon Polly Configuration
POLLY_VOICE_ID = os.getenv('POLLY_VOICE_ID', 'Joanna')  # Default to Joanna voice

# Backward compatibility
USE_ELEVENLABS = VOICE_PROVIDER == 'elevenlabs'
USE_POLLY = VOICE_PROVIDER == 'polly'

# Print voice provider info
print(f"🎙️ Voice Provider: {VOICE_PROVIDER.upper()}")
if VOICE_PROVIDER == 'polly':
    print(f"   Polly Voice: {POLLY_VOICE_ID}")
elif VOICE_PROVIDER == 'elevenlabs':
    print(f"   ElevenLabs Voice ID: {ELEVENLABS_VOICE_ID}")
elif VOICE_PROVIDER == 'openai':
    print(f"   OpenAI Voice: {VOICE}")

# AWS S3 Configuration
AWS_ACCESS_KEY_ID = os.getenv('AWS_ACCESS_KEY_ID')
AWS_SECRET_ACCESS_KEY = os.getenv('AWS_SECRET_ACCESS_KEY')
AWS_REGION = os.getenv('AWS_REGION', 'eu-west-2')
BUCKET_NAME = os.getenv('BUCKET_NAME')

# Validate AWS credentials
if not AWS_ACCESS_KEY_ID or not AWS_SECRET_ACCESS_KEY:
    print("⚠️ WARNING: AWS credentials not found in environment variables!")
    print(f"   AWS_ACCESS_KEY_ID: {'SET' if AWS_ACCESS_KEY_ID else 'NOT SET'}")
    print(f"   AWS_SECRET_ACCESS_KEY: {'SET' if AWS_SECRET_ACCESS_KEY else 'NOT SET'}")
else:
    print(f"✅ AWS S3 configured: bucket={BUCKET_NAME}, region={AWS_REGION}")

# Validate Vapi credentials
if VAPI_API_KEY:
    print(f"✅ Vapi API Key configured")
    print(f"   Assistant ID: {VAPI_ASSISTANT_ID}")
    print(f"   Org ID: {VAPI_ORG_ID}")
else:
    print("⚠️ WARNING: Vapi API key not found. Set VAPI_API_KEY in .env to use Vapi")

