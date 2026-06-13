"""
Week 1 – Kafka Consumer
------------------------
Subscribes to Kafka job topics and persists incoming events to SQLite
(simulating the pipeline: Kafka → Spark Structured Streaming → SQL DB).

Run:  python kafka_setup/consumer.py
Requires: kafka-python  (pip install kafka-python)

Falls back to a mock replay of sample events when Kafka is unavailable.
"""

import json
import sqlite3
import logging
import os
import sys
from datetime import datetime, timezone

# Allow imports from parent directory
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)

try:
    from kafka import KafkaConsumer
    from kafka.errors import NoBrokersAvailable
    KAFKA_AVAILABLE = True
except ImportError:
    KAFKA_AVAILABLE = False

KAFKA_BOOTSTRAP = 'localhost:9092'
TOPICS          = ['new_jobs', 'updated_jobs', 'expired_jobs']
GROUP_ID        = 'bda_job_consumer_group'
DB_PATH         = os.path.join(os.path.dirname(__file__), '..', 'sql', 'jobs.db')


# ─────────────────────────────────────────────────────────────────────────────
# DB helpers
# ─────────────────────────────────────────────────────────────────────────────

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def persist_event(event: dict):
    """Save raw event to kafka_events and upsert into jobs table."""
    conn = get_conn()
    try:
        # 1. Log raw event
        conn.execute(
            """INSERT INTO kafka_events (topic, key_val, value, received_at)
               VALUES (?, ?, ?, ?)""",
            (
                event.get('event_type', 'unknown'),
                str(event.get('job_id')),
                json.dumps(event),
                datetime.now(timezone.utc).isoformat(),
            )
        )

        # 2. Persist job to jobs table (only for new/updated events)
        if event.get('event_type') in ('new', 'updated'):
            skills_str = ', '.join(event.get('skills', []))
            conn.execute(
                """INSERT OR IGNORE INTO jobs
                   (title, company, location, skills, salary_min, salary_max, source)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    event['title'],
                    event['company'],
                    event['location'],
                    skills_str,
                    event.get('salary_min', 0),
                    event.get('salary_max', 0),
                    'kafka',
                )
            )

        conn.commit()
    finally:
        conn.close()


def show_summary():
    conn  = get_conn()
    total = conn.execute("SELECT COUNT(*) FROM jobs WHERE source='kafka'").fetchone()[0]
    evts  = conn.execute("SELECT COUNT(*) FROM kafka_events").fetchone()[0]
    conn.close()
    logger.info(f"DB summary: kafka_jobs={total}, kafka_events={evts}")


# ─────────────────────────────────────────────────────────────────────────────
# Real Kafka consumer
# ─────────────────────────────────────────────────────────────────────────────

def run_kafka_consumer(max_messages: int = 20):
    consumer = KafkaConsumer(
        *TOPICS,
        bootstrap_servers=KAFKA_BOOTSTRAP,
        group_id=GROUP_ID,
        auto_offset_reset='earliest',
        enable_auto_commit=True,
        value_deserializer=lambda m: json.loads(m.decode('utf-8')),
        consumer_timeout_ms=5000,   # stop after 5 s of silence
    )
    logger.info(f"Subscribed to topics: {TOPICS}")

    count = 0
    for message in consumer:
        event = message.value
        logger.info(
            f"[{message.topic}] partition={message.partition} "
            f"offset={message.offset} job_id={event.get('job_id')} "
            f"title={event.get('title')!r}"
        )
        persist_event(event)
        count += 1
        if count >= max_messages:
            break

    consumer.close()
    logger.info(f"Consumer stopped after {count} messages.")
    show_summary()


# ─────────────────────────────────────────────────────────────────────────────
# Mock consumer (replays sample events when Kafka is unavailable)
# ─────────────────────────────────────────────────────────────────────────────

SAMPLE_EVENTS = [
    {"event_type": "new",     "job_id": 1001, "title": "Data Engineer",    "company": "Google",    "location": "Remote",        "skills": ["Python", "Spark", "Kafka"], "salary_min": 120000, "salary_max": 180000},
    {"event_type": "new",     "job_id": 1002, "title": "ML Engineer",      "company": "Amazon",    "location": "New York",      "skills": ["TensorFlow", "Python", "Docker"], "salary_min": 130000, "salary_max": 200000},
    {"event_type": "updated", "job_id": 1003, "title": "Backend Dev",      "company": "Stripe",    "location": "San Francisco", "skills": ["Node.js", "PostgreSQL", "Redis"], "salary_min": 100000, "salary_max": 150000},
    {"event_type": "new",     "job_id": 1004, "title": "Data Scientist",   "company": "Netflix",   "location": "London",        "skills": ["Python", "SQL", "PyTorch"], "salary_min": 110000, "salary_max": 170000},
    {"event_type": "expired", "job_id": 1005, "title": "DevOps Engineer",  "company": "Microsoft", "location": "Toronto",       "skills": ["Kubernetes", "Docker", "AWS"], "salary_min": 95000,  "salary_max": 140000},
]


def run_mock_consumer():
    logger.info("[MOCK] Replaying sample Kafka events …")
    for event in SAMPLE_EVENTS:
        logger.info(
            f"[MOCK] topic={TOPICS[0]}  job_id={event['job_id']}  "
            f"title={event['title']!r}  type={event['event_type']}"
        )
        persist_event(event)
    logger.info("[MOCK] All sample events processed.")
    show_summary()


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    from sql.init_db import init_db
    init_db()

    if KAFKA_AVAILABLE:
        try:
            run_kafka_consumer()
        except NoBrokersAvailable:
            logger.warning("Kafka broker unavailable. Falling back to mock consumer.")
            run_mock_consumer()
    else:
        logger.warning("kafka-python not installed. Running mock consumer.")
        run_mock_consumer()
