# app/mq.py
import json, uuid, pika, threading, time
from app import config

def declare_topology_if_needed(ch):
    ch.exchange_declare(
        exchange=config.EXCHANGE,
        exchange_type="x-delayed-message",
        durable=True,
        arguments={"x-delayed-type": "direct"},
    )
    ch.exchange_declare(exchange=config.DLX_EXCHANGE, exchange_type="direct", durable=True)
    ch.queue_declare(
        queue=config.QUEUE,
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-dead-letter-exchange": config.DLX_EXCHANGE,
            "x-dead-letter-routing-key": config.DLQ_RK,
        },
    )
    ch.queue_bind(queue=config.QUEUE, exchange=config.EXCHANGE, routing_key=config.ROUTING_KEY)
    ch.queue_declare(queue=config.DLQ, durable=True)
    ch.queue_bind(queue=config.DLQ, exchange=config.DLX_EXCHANGE, routing_key=config.DLQ_RK)

def publish_json(payload: dict, delay_ms: int = 0, message_id: str | None = None) -> bool:
    params = pika.URLParameters(config.RABBIT_URL)
    try:
        with pika.BlockingConnection(params) as conn:
            ch = conn.channel()
            # Ensure topology
            declare_topology_if_needed(ch)

            # Return-callback for unroutable (paired with mandatory=True)
            returned_evt = threading.Event()
            returned_info = {"rk": None, "code": None, "text": None}
            def on_return(channel, method, properties, body):
                returned_info["rk"] = method.routing_key
                returned_info["code"] = method.reply_code
                returned_info["text"] = method.reply_text
                returned_evt.set()
            ch.add_on_return_callback(on_return)

            props = pika.BasicProperties(
                content_type="application/json",
                delivery_mode=2,
                message_id=message_id or str(uuid.uuid4()),
                headers={"x-delay": int(delay_ms)},
            )

            ch.basic_publish(
                exchange=config.EXCHANGE,
                routing_key=config.ROUTING_KEY,
                body=json.dumps(payload),
                properties=props,
                mandatory=True,
            )

            # Wait briefly for possible basic.return (unroutable)
            returned_evt.wait(timeout=2.0)
            if returned_evt.is_set():
                print(f"[MQ] Unroutable (NO_ROUTE). rk={returned_info['rk']} code={returned_info['code']} msg={returned_info['text']}")
                return False

            # If no return was received, consider it published
            return True

    except pika.exceptions.ChannelClosedByBroker as e:
        print(f"[MQ] ChannelClosedByBroker: code={e.reply_code} text={e.reply_text}  (Plugin enabled? Exchange type ok?)")
        return False
    except pika.exceptions.ProbableAuthenticationError as e:
        print(f"[MQ] AuthError: {e}")
        return False
    except pika.exceptions.AMQPConnectionError as e:
        print(f"[MQ] ConnError: {e}")
        return False
    except Exception as e:
        print(f"[MQ] Unexpected: {e}")
        return False

# Backward-compat alias (in case worker imports the old name)
def declare_topology(channel):
    return declare_topology_if_needed(channel)