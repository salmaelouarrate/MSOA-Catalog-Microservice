
import json
import os

import psycopg
from kafka import KafkaConsumer
from psycopg.rows import dict_row

KAFKA_BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "msoa-catalog-kafka:19092"
)

READ_MODEL_DSN = os.getenv(
    "READ_MODEL_DATABASE_URL",
    "host=host.docker.internal port=5433 "
    "dbname=catalog_read_db user=catalog_user "
    "password=CatalogLab8_2026"
)

consumer = KafkaConsumer(
    "catalog-events",
    bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
    group_id="catalog-read-model-group",
    auto_offset_reset="earliest",
    enable_auto_commit=False,
    value_deserializer=lambda value: json.loads(value.decode("utf-8"))
)

print("Catalog Read Model Consumer started...")

for message in consumer:
    event = message.value
    event_type = event.get("event_type")
    product_id = event.get("product_id")
    product = event.get("product")

    try:
        with psycopg.connect(READ_MODEL_DSN, row_factory=dict_row) as conn:
            with conn.cursor() as cur:

                if event_type in ("PRODUCT_CREATED", "PRODUCT_UPDATED"):
                    if not product:
                        raise ValueError("Event has no product data")

                    cur.execute(
                        """
                        INSERT INTO product_read_model
                        (id, name, category, price, image,
                         description, currency, updated_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (id) DO UPDATE SET
                            name = EXCLUDED.name,
                            category = EXCLUDED.category,
                            price = EXCLUDED.price,
                            image = EXCLUDED.image,
                            description = EXCLUDED.description,
                            currency = EXCLUDED.currency,
                            updated_at = NOW()
                        """,
                        (
                            product_id,
                            product["name"],
                            product["category"],
                            product["price"],
                            product.get("image", ""),
                            product.get("description", ""),
                            product.get("currency", "MAD")
                        )
                    )

                elif event_type == "PRODUCT_DELETED":
                    cur.execute(
                        "DELETE FROM product_read_model WHERE id = %s",
                        (product_id,)
                    )

                else:
                    print(f"Unknown event: {event_type}")
                    consumer.commit()
                    continue

        consumer.commit()
        print(f"Processed {event_type} for product {product_id}")

    except Exception as error:
        print(f"Error processing event: {error}")
        break
