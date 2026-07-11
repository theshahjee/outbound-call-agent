# Outbound Call Agent

An AI-powered outbound voice-calling backend that phones leads, holds a natural
spoken conversation, qualifies them against a configurable set of eligibility
criteria, and persists structured results — recordings and transcripts included.

Built around a FastAPI service that orchestrates telephony (Twilio or Vapi), a
real-time LLM conversation loop (OpenAI Realtime), and pluggable text-to-speech
providers (Amazon Polly, ElevenLabs, or OpenAI voices).

> The bundled example agent qualifies UK households for the ECO4 home-energy
> grant scheme, but the conversation flow, eligibility questions, and data model
> are all driven from configuration and can be adapted to any outbound
> qualification use case.

![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688)
![Docker](https://img.shields.io/badge/docker-compose-2496ED)

---

## Features

- **Automated outbound calling** — places calls to a contact list and drives the
  whole conversation with no human agent.
- **Real-time voice conversation** — bi-directional audio streaming over
  WebSockets with barge-in (the agent stops talking the moment the caller does).
- **Pluggable voice providers** — switch between Amazon Polly, ElevenLabs, and
  OpenAI voices with a single environment variable (`VOICE_PROVIDER`).
- **Two orchestration paths** — run the call yourself over Twilio Media Streams,
  or delegate the whole call to [Vapi](https://vapi.ai) with the same data model.
- **Structured lead capture** — the LLM calls typed functions
  (`save_eligibility`, `save_customer_info`, `save_survey_info`, `end_call`) so
  every answer is written to the database as it is collected.
- **Recordings & transcripts** — call recordings and transcripts are uploaded to
  S3 and exposed through the API via presigned URLs.
- **Background campaign runner** — a Celery beat task continuously picks up
  pending contacts and dials them, with retry/backoff.
- **Production-ready packaging** — multi-stage Docker build, Docker Compose
  stack, Alembic migrations, health checks, and a non-root runtime user.

---

## Tech Stack

| Area            | Technology                                             |
| --------------- | ------------------------------------------------------ |
| Language        | Python 3.12 (async)                                    |
| Web framework   | FastAPI + Uvicorn                                       |
| Database        | PostgreSQL (async via SQLAlchemy + asyncpg)            |
| Migrations      | Alembic                                                 |
| Background jobs | Celery + Redis (broker & result backend)              |
| Telephony       | Twilio (Media Streams) · Vapi (managed voice agent)   |
| LLM             | OpenAI Realtime API / GPT-4o                            |
| Text-to-speech  | Amazon Polly · ElevenLabs · OpenAI voices             |
| Storage         | AWS S3 (recordings & transcripts)                      |
| Packaging       | Docker, Docker Compose                                 |

---

## Architecture

```
                       ┌──────────────────────────────┐
                       │        FastAPI service        │
                       │                               │
   Twilio / Vapi  ───► │  /calls   /vapi   /contacts   │ ◄─── REST clients
   (phone network)     │  /leads   /recordings /health │
                       └───────────────┬───────────────┘
                                       │
          ┌────────────────────────────┼────────────────────────────┐
          │                            │                             │
   ┌──────▼──────┐            ┌────────▼────────┐            ┌───────▼───────┐
   │  PostgreSQL │            │  OpenAI Realtime │            │    AWS S3     │
   │ leads /     │            │  (conversation + │            │  recordings + │
   │ contacts    │            │  transcription)  │            │  transcripts  │
   └─────────────┘            └────────┬─────────┘            └───────────────┘
                                       │ text out
                          ┌────────────▼─────────────┐
                          │   Voice provider (TTS)    │
                          │  Polly | ElevenLabs |     │
                          │  OpenAI  → μ-law → Twilio │
                          └───────────────────────────┘

   Celery beat ──► every 60s: pick up pending contacts ──► place outbound call
```

**Twilio path:** Twilio streams call audio to the app over a WebSocket. Inbound
audio is transcribed by the OpenAI Realtime API; the model's text responses are
synthesized by the selected voice provider, converted to μ-law/8kHz, and streamed
back to the caller.

**Vapi path:** the app hands the assistant configuration and system prompt to
Vapi, which orchestrates the entire call and calls back into the app's webhook
endpoints to persist eligibility, customer, and survey data.

---

## Project Structure

```
.
├── outbound_call_agent/
│   ├── app/
│   │   ├── api/routes/       # FastAPI routers: calls, contacts, leads,
│   │   │                     #   recordings, vapi, health
│   │   ├── core/             # config, system prompts, Vapi config, call state
│   │   ├── constants/        # OpenAI / Vapi function (tool) definitions
│   │   ├── database/         # SQLAlchemy models, CRUD, Pydantic schemas
│   │   ├── jobs/             # Celery app + periodic outbound-call task
│   │   ├── services/         # Twilio, Vapi, OpenAI, Polly, ElevenLabs, S3,
│   │   │                     #   recordings, lead service
│   │   ├── utils/            # transcript logging, contact import helpers
│   │   └── main.py           # FastAPI app entry point
│   ├── alembic/              # database migrations
│   ├── celery.service        # sample systemd unit for the Celery worker
│   └── start_celery.sh        # local Celery worker launcher
├── scripts/init-db.sql        # Postgres init (extensions)
├── docker-compose.yml         # postgres + app + redis
├── Dockerfile                 # multi-stage production image
├── Makefile                   # build / up / migrate / logs / health helpers
├── alembic.ini
├── requirements.txt
└── .env.example               # all supported environment variables
```

---

## Getting Started

### Prerequisites

- Docker & Docker Compose (recommended path), **or** Python 3.12 + PostgreSQL +
  Redis for a local install.
- Accounts / API keys for the services you intend to use: Twilio and/or Vapi,
  OpenAI, AWS (S3 + Polly), and/or ElevenLabs. A publicly reachable URL (e.g. an
  [ngrok](https://ngrok.com) tunnel) is required for telephony webhooks.

### 1. Configure environment

```bash
cp .env.example .env
# Edit .env and fill in your own credentials.
```

Every supported variable is documented in [`.env.example`](./.env.example).
At minimum you need the database settings, a telephony provider (Twilio or Vapi),
`OPENAI_API_KEY`, and credentials for whichever `VOICE_PROVIDER` you select.

### 2. Run with Docker (recommended)

```bash
make setup      # build images, start services, run migrations, health-check
```

This brings up PostgreSQL, Redis, and the API. When it finishes, the interactive
API docs are available at **http://localhost:8010/docs**.

Useful commands:

```bash
make up          # start services
make logs-app    # follow application logs
make migrate     # run database migrations
make db-shell    # open a psql shell
make down        # stop services
```

### 3. Run locally (without Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Ensure PostgreSQL and Redis are running and .env points at them, then:
alembic upgrade head

cd outbound_call_agent
uvicorn app.main:app --host 0.0.0.0 --port 8010 --reload
```

Start the background campaign worker in a separate terminal:

```bash
cd outbound_call_agent
celery -A app.jobs.celery worker --beat --loglevel=info --pool=solo
```

### 4. Try it

- Interactive API docs (Swagger UI): `http://localhost:8010/docs`
- Health check: `GET http://localhost:8010/health`
- Start a call (Twilio): `POST /calls/start`
- Start a call (Vapi): `POST /vapi/start-call`
- Inspect captured leads: `GET /leads/` and `GET /leads/eligible`
- List recordings & transcripts: `GET /recordings/`

> **Screenshots / demo:** the service is a backend API — the quickest visual tour
> is the auto-generated Swagger UI at `/docs`. _(Placeholder: add a screenshot of
> the docs page or a short call-flow recording here.)_

---

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](./CONTRIBUTING.md) for the
workflow, coding conventions, and how to run the project locally.

---

## License

Released under the [MIT License](./LICENSE).

---

## Author

**Abdullah Mughees** — Backend & AI Engineer

- Portfolio: https://abdullah-mughees.vercel.app
- GitHub: https://github.com/theshahjee
- LinkedIn: https://www.linkedin.com/in/abdullahmughees/
