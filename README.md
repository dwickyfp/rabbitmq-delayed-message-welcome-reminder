# Signup + Email Confirmation with RabbitMQ Delayed Message

This project demonstrates a “signup + email confirmation” flow with:
- Send confirmation email immediately after user signup
- Schedule a reminder email with a delay if the user has not confirmed
- Send a welcome email immediately after the user confirms

Message delay is implemented with RabbitMQ’s Delayed Message Exchange plugin (x-delayed-message). A worker consumes messages and sends emails using Resend.

## High-level Architecture

Components:
- API (FastAPI)
  - POST /signup: persist user, then publish a confirmation email message to MQ
  - GET /confirm: mark user as confirmed, then publish a welcome email message to MQ
- MQ (RabbitMQ)
  - Delayed exchange type: x-delayed-message (direct)
  - Quorum queue bound to the delayed exchange
  - DLX (dead-letter exchange) and DLQ
- Worker
  - Consumes messages from the queue (confirmation, reminder, welcome)
  - Sends emails via Resend
  - Retries with backoff by re-publishing if delivery fails

Flow:
1) Client calls POST /signup
2) API publishes a confirmation message (delay=0)
3) API also publishes a reminder message with x-delay (e.g., 5 minutes)
4) Worker receives the confirmation message and sends the email via Resend
5) User clicks the confirmation link (GET /confirm?token=…)
6) API publishes a welcome message; worker sends the welcome email
7) If the user does not confirm when the delay elapses, the worker sends the reminder. If the user has confirmed, the worker skips it.

## How the Delay Works (RabbitMQ)

- Uses x-delayed-message exchange (plugin required)
- The publisher sets the “x-delay” header in message properties
- The broker holds the message for the specified delay, then routes it to the bound queue; the worker receives it once the delay expires

Implementation details:
- Exchange: x-delayed-email (type: x-delayed-message, x-delayed-type=direct)
- Routing key: email.send
- Queue: email.queue (quorum), bound to the exchange by the routing key
- DLX: email.dlx, DLQ: email.dlq, DLQ routing key: email.failed

## Important Files

- RabbitMQ topology and publishing helpers:
  - [app/mq.py](app/mq.py)
- Application configuration (DB, Rabbit, Resend, MQ constants, reminder delay):
  - [app/config.py](app/config.py)
- API endpoints (signup, confirm):
  - [app/main.py](app/main.py)
- Email worker (consumer + retry/backoff + send via Resend):
  - [app/workers/email_worker.py](app/workers/email_worker.py)
- Docker Compose stack (RabbitMQ + API + Worker + Postgres):
  - [docker-compose.yml](docker-compose.yml)
- Standalone script to test sending directly to Resend:
  - [test_email.py](test_email.py)

## Prerequisites

- Docker and Docker Compose
- Resend account and a valid API key
- A verified sender domain in Resend (recommended)

## Environment

Configure at project root in [.env](.env), for example:
```
RESEND_API_KEY=re_xxxxxxxxxxxxxxxxxxxxxxxxxxxxx
EMAIL_FROM=Your Brand <no-reply@your-verified-domain.com>
DATABASE_URL=postgresql+psycopg2://postgres:postgres@db:5432/postgres
RABBIT_URL=amqp://guest:guest@rabbitmq:5672/%2F
API_BASE_URL=http://localhost:8000
```

Notes:
- Docker Compose injects variables with `env_file: .env` for both api and worker.
- The Python application also calls `load_dotenv` for local/non-Compose runs (see [app/config.py](app/config.py)).

## Run the Stack

```
docker compose up -d
```

RabbitMQ Management UI is available at:
- http://localhost:15672 (user: guest, pass: guest)

## Usage

1) Signup
```
curl -X POST http://localhost:8000/signup \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","name":"User"}'
```
A JSON response contains id, email, and confirmed=false.

2) Confirmation email
- The worker consumes a “confirmation” message and sends the confirmation email via Resend.
- You will receive an email with a confirm link: GET /confirm?token=…

3) Confirm
Open the link or call it manually:
```
curl "http://localhost:8000/confirm?token=...token-from-email..."
```
On success:
- The user is marked confirmed
- API publishes a welcome message; the worker sends a welcome email

4) Reminder (scheduled)
- During signup, the API also schedules a reminder using x-delay for REMINDER_DELAY_MS (see [app/config.py](app/config.py))
- If the user is still not confirmed when the delay elapses, the worker sends a reminder
- If the user has already confirmed, the worker skips the reminder

## Retry / Backoff / DLQ

- If sending via Resend fails, the worker applies retry with backoff
- Mechanism: ACK the message and re-publish it with headers x-retry-count and x-delay (next backoff)
- After exceeding MAX_RETRY, the worker NACKs with requeue=false, sending the message to DLQ

See logic in:
- [app/workers/email_worker.py](app/workers/email_worker.py)

## Observability

Worker logs (follow tail):
```
docker compose logs worker --tail=200 -f
```
You should see:
- Message receipt (type, to, subject, retry, msg_id)
- Resend send attempts, success with returned id, or detailed diagnostics on failure
- For cases where the SDK error lacks an HTTP response, the worker prints a diagnostic GET to Resend to show status/body

RabbitMQ state:
- Topology (exchange/queue/bindings) is declared automatically (see [app/mq.py](app/mq.py))
- You can inspect via Management UI

## Direct Resend Testing

To test directly against Resend without MQ:
```
python test_email.py
```
Make sure your [.env](.env) has a valid key and a verified sender.

## Troubleshooting

- API returns 500 “Failed to queue confirmation email”
  - Ensure x-delayed-message plugin is enabled (Compose already does this)
  - Ensure the exchange/queue/binding are correct (topology is created automatically)
  - Cek Resend dashboard apakah pengiriman tercatat sukses
  - Bila menggunakan sandbox/sender default, ada batasan penerima

## Jalankan Ulang Setelah Perubahan

Setelah mengubah .env atau code:
```
docker compose up -d --build api worker
```

## Lisensi

Gunakan sesuai kebutuhan; contoh ini bersifat edukatif.