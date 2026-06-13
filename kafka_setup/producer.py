"""
Week 1 – Kafka Producer
------------------------
Simulates a real-time job feed by publishing job events to Kafka topics:
  - new_jobs
  - updated_jobs
  - expired_jobs

Run:  python kafka_setup/producer.py
Requires: kafka-python  (pip install kafka-python)

If Kafka is not running locally, the script falls back to
a mock mode that prints messages to stdout — useful for testing
without a full Kafka cluster.
"""

import json
import time
import random
import logging
from datetime import datetime, timezone

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)

# ── Try importing kafka-python ────────────────────────────────────────────────
try:
    from kafka import KafkaProducer
    from kafka.errors import NoBrokersAvailable
    kafka_available = True
except ImportError:
    kafka_available = False
    logger.warning("kafka-python not installed. Install with: pip install kafka-python")

KAFKA_BOOTSTRAP = 'localhost:9092'
TOPICS = {
    'new':     'new_jobs',
    'updated': 'updated_jobs',
    'expired': 'expired_jobs',
}

# ── Sample data ───────────────────────────────────────────────────────────────
TITLES    = ["Data Engineer", "ML Engineer", "Backend Dev", "Data Scientist", "DevOps Engineer"]
COMPANIES = ["Google", "Meta", "Amazon", "Microsoft", "Netflix", "Stripe", "Uber"]
LOCATIONS = ["New York", "London", "Remote", "Toronto", "San Francisco", "Lahore", "Dubai"]
SKILLS    = ["Python", "Spark", "Kafka", "SQL", "Docker", "Kubernetes", "TensorFlow", "React"]


def make_job_event(event_type: str) -> dict:
    """Build a realistic job event payload."""
    return {
        "event_type":  event_type,
        "job_id":      random.randint(1000, 9999),
        "title":       random.choice(TITLES),
        "company":     random.choice(COMPANIES),
        "location":    random.choice(LOCATIONS),
        "skills":      random.sample(SKILLS, k=random.randint(3, 6)),
        "salary_min":  random.randint(60, 150) * 1000,
        "salary_max":  random.randint(160, 250) * 1000,
        "source":      "kafka_producer",
        "timestamp":   datetime.now(timezone.utc).isoformat(),
    }


# ── Mock producer (no Kafka required) ────────────────────────────────────────
class MockProducer:
    """Prints messages to stdout instead of sending to Kafka."""

    def send(self, topic: str, value, key: bytes = None):
        # Handle both dict and bytes input
        if isinstance(value, dict):
            msg = value
        else:
            msg = json.loads(value.decode())
        logger.info(f"[MOCK] topic={topic!r:20s}  job_id={msg['job_id']}  title={msg['title']!r}")

    def flush(self):
        pass

    def close(self):
        logger.info("[MOCK] Producer closed.")


# ── Real Kafka producer ───────────────────────────────────────────────────────
def build_producer():
    if not kafka_available:
        logger.warning("kafka-python not installed. Using MockProducer.")
        return MockProducer()
    try:
        producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP,
            value_serializer=lambda v: json.dumps(v).encode('utf-8'),
            key_serializer=lambda k: str(k).encode('utf-8') if k else None,
            acks='all',
            retries=3,
        )
        logger.info(f"Connected to Kafka at {KAFKA_BOOTSTRAP}")
        return producer
    except NoBrokersAvailable:
        logger.warning(
            f"Kafka broker not reachable at {KAFKA_BOOTSTRAP}. "
            "Start Kafka or see README. Falling back to MockProducer."
        )
        return MockProducer()


def run(num_messages: int = 20, delay: float = 0.5):
    """Publish num_messages events across topics."""
    producer = build_producer()
    event_types = ['new', 'updated', 'expired']
    weights     = [0.7, 0.2, 0.1]       # mostly new jobs

    logger.info(f"Starting producer – sending {num_messages} messages …")

    for i in range(num_messages):
        e_type = random.choices(event_types, weights=weights)[0]
        topic  = TOPICS[e_type]
        event  = make_job_event(e_type)

        producer.send(topic, value=event, key=event['job_id'])

        if (i + 1) % 5 == 0:
            logger.info(f"  Sent {i + 1}/{num_messages} messages …")

        time.sleep(delay)

    producer.flush()
    producer.close()
    logger.info("Producer finished.")


if __name__ == '__main__':
    run(num_messages=20, delay=0.3)
