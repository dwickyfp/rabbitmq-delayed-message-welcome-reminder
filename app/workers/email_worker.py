import json
import os
import time
import pika
import resend
import requests
import sys
import traceback
from sqlalchemy.orm import Session
from app import config
from app.db import SessionLocal, init_db, User
from app.mq import declare_topology_if_needed
from dotenv import load_dotenv

load_dotenv()

# Resend
resend.api_key = config.RESEND_API_KEY

# Ensure worker logs flush in Docker (non-TTY stdout can buffer)
try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

MAX_RETRY = 5
BACKOFF_MS = [60_000, 5*60_000, 15*60_000, 30*60_000, 60*60_000]  # 1m,5m,15m,30m,60m

def setup(ch: pika.adapters.blocking_connection.BlockingChannel):
    declare_topology_if_needed(ch)

def send_email(to, subject, html=None, text=None) -> bool:
    try:
        # Build params exactly like in [python.Emails.send() usage](test_email.py:9)
        to_list = [to] if isinstance(to, str) else list(to or [])
        if not to_list:
            print(f"[{int(time.time())}] Resend skip: empty recipients", flush=True)
            return False

        params: resend.Emails.SendParams = {
            "from": config.EMAIL_FROM,
            "to": to_list,
            "subject": subject,
        }
        if html:
            params["html"] = html
        if text:
            params["text"] = text

        print(f"[{int(time.time())}] Resend send attempt: from={params['from']} to={params['to']} subject={subject}", flush=True)
        res = resend.Emails.send(params)

        # Expect dict with 'id' on success
        msg_id = None
        try:
            msg_id = (res or {}).get("id")
        except Exception as e:
            print(f"Error sent email : {str(e)}")
            msg_id = None

        if msg_id:
            print(f"[{int(time.time())}] Resend sent OK: id={msg_id}", flush=True)
            return True

        print(f"[{int(time.time())}] Resend returned no id, response={res!r}", flush=True)
        return False

    except Exception as e:
        print(f"[{int(time.time())}] Resend unexpected error: {type(e).__name__}: {e}", flush=True)
        return False

def republish_with_backoff(ch, payload, headers):
    retry = int(headers.get("x-retry-count", 0)) + 1
    if retry > MAX_RETRY:
        # Gagal permanen -> DLQ via NACK (dibawah)
        return False
    delay_ms = BACKOFF_MS[min(retry-1, len(BACKOFF_MS)-1)]
    nh = dict(headers)
    nh["x-retry-count"] = retry
    nh["x-delay"] = delay_ms

    props = pika.BasicProperties(
        content_type="application/json",
        delivery_mode=2,
        headers=nh,
        message_id=(headers.get("message_id") or payload.get("message_id")),
    )
    ok = ch.basic_publish(
        exchange=config.EXCHANGE,
        routing_key=config.ROUTING_KEY,
        body=json.dumps(payload),
        properties=props,
        mandatory=True,
    )
    print(f"Re-published for retry #{retry} with delay {delay_ms/1000:.0f}s (ok={ok})", flush=True)
    return True

def should_send_reminder(user_id: int) -> bool:
    db: Session = SessionLocal()
    try:
        u = db.query(User).filter(User.id == user_id).first()
        return bool(u and not u.confirmed)
    finally:
        db.close()

def on_message(ch, method, properties, body):
    # competing consumers: manual ack, prefetch=1
    try:
        msg = json.loads(body)
    except Exception:
        print("Poison message (invalid JSON). NACK -> DLQ", flush=True)
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
        return

    headers = properties.headers or {}
    typ = msg.get("type")
    to = msg.get("to")
    subject = msg.get("subject")
    html = msg.get("html")
    text = msg.get("text")
    user_id = msg.get("user_id")
    retry = int(headers.get("x-retry-count", 0))

    mid = getattr(properties, "message_id", None)
    print(f"[{int(time.time())}] PID={os.getpid()} type={typ} to={to} retry={retry} subject={subject} msg_id={mid}", flush=True)

    # Logic khusus reminder: cek status dulu
    if typ == "reminder" and user_id:
        if not should_send_reminder(user_id):
            print("User already confirmed. Skip reminder.", flush=True)
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

    ok = send_email(to=to, subject=subject, html=html, text=text)
    if ok:
        ch.basic_ack(delivery_tag=method.delivery_tag)
    else:
        # kalau masih ada slot retry → ACK & re-publish dgn backoff
        if republish_with_backoff(ch, msg, headers):
            ch.basic_ack(delivery_tag=method.delivery_tag)
        else:
            # sudah exceed → NACK requeue=False → DLQ
            print("Exceeded max retry. NACK -> DLQ", flush=True)
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

def main():
    init_db()
    params = pika.URLParameters(config.RABBIT_URL)
    with pika.BlockingConnection(params) as conn:
        ch = conn.channel()
        setup(ch)
        # Log Resend config summary (mask API key)
        try:
            masked_key = f"***{config.RESEND_API_KEY[-4:]}" if config.RESEND_API_KEY and len(config.RESEND_API_KEY) >= 4 else "MISSING"
        except Exception:
            masked_key = "UNKNOWN"
        print(f"[{int(time.time())}] Resend configured: from={config.EMAIL_FROM} key={masked_key}", flush=True)
        ch.basic_qos(prefetch_count=1)  # kunci competing-consumers
        ch.basic_consume(queue=config.QUEUE, on_message_callback=on_message, auto_ack=False)
        print("Email worker running...", flush=True)
        ch.start_consuming()

if __name__ == "__main__":
    main()