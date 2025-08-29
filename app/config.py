import os
from dotenv import load_dotenv

# Load variables from .env when present (useful for local dev or non-compose runs)
# In Docker Compose, env_file: .env already injects env vars; this is a no-op there.
load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./app.db")
RABBIT_URL   = os.environ.get("RABBIT_URL", "amqp://guest:guest@localhost:5672/%2F")
RESEND_API_KEY = os.environ["RESEND_API_KEY"]
EMAIL_FROM     = os.environ["EMAIL_FROM"]
API_BASE_URL   = os.environ.get("API_BASE_URL", "http://localhost:8000")

# MQ constants
EXCHANGE         = "x-delayed-email"
ROUTING_KEY      = "email.send"
QUEUE            = "email.queue"
DLX_EXCHANGE     = "email.dlx"
DLQ              = "email.dlq"
DLQ_RK           = "email.failed"

# Reminder delay (ms)
REMINDER_DELAY_MS = 5 * 60 * 1000  # 5 menit