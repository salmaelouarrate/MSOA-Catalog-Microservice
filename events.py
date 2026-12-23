import json
import os
from datetime import datetime, timezone

from kafka import KafkaProducer

KAFKA_BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "msoa-catalog-kafka:19092"
)

TOPIC_NAME = "catalog-events"

_producer = None


def get_producer():
    global _producer

    if _producer is None:
        _producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=lambda value: json.dumps(value).encode("utf-8"),
            acks="all",
            retries=5
        )

    return _producer


def publish_catalog_event(event_type: str, product_id: int, product=None):
    event = {
        "event_type": event_type,
        "product_id": product_id,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "product": product
    }

    future = get_producer().send(TOPIC_NAME, value=event)
    metadata = future.get(timeout=10)

    return {
        "topic": metadata.topic,
        "partition": metadata.partition,
        "offset": metadata.offset
    }

