"""
Week 3 – Spark Structured Streaming from Kafka
==============================================
Real-time job data processing using Spark Structured Streaming:
- Consumes events from Kafka topics (new_jobs, updated_jobs, expired_jobs)
- Processes data in micro-batches with cleaning, normalization, enrichment
- Calculates trending skills over rolling time windows
- Persists to SQLite and Vector DB
- Supports watermarking for late-arriving data

Usage:
  streaming = SparkStructuredStreaming(db_path="./sql/jobs.db")
  streaming.start()  # Blocks until Ctrl+C

Architecture:
  Kafka Topics (new_jobs, updated_jobs, expired_jobs)
    ↓
  Spark Structured Streaming (readStream)
    ↓
  Data cleaning & enrichment (UDFs)
    ↓
  Trending skills calculation (Window functions)
    ↓
  Write to SQL DB & Vector DB (writeStream)
"""

import os
import json
import logging
import sqlite3
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta, timezone

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import PySpark
try:
    from pyspark.sql import SparkSession, DataFrame, Window
    from pyspark.sql import functions as F
    from pyspark.sql.types import (
        StructType, StructField, StringType, IntegerType, DoubleType,
        TimestampType, ArrayType
    )
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False
    logger.warning("PySpark not available")

try:
    from kafka import KafkaConsumer
    KAFKA_AVAILABLE = True
except ImportError:
    KAFKA_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
# Kafka Message Schema
# ─────────────────────────────────────────────────────────────────────────────

KAFKA_SCHEMA = StructType([
    StructField("event_type", StringType(), True),
    StructField("job_id", IntegerType(), True),
    StructField("title", StringType(), True),
    StructField("company", StringType(), True),
    StructField("location", StringType(), True),
    StructField("skills", ArrayType(StringType()), True),
    StructField("salary_min", IntegerType(), True),
    StructField("salary_max", IntegerType(), True),
    StructField("source", StringType(), True),
    StructField("timestamp", StringType(), True),
])


# ─────────────────────────────────────────────────────────────────────────────
# Spark Structured Streaming Engine
# ─────────────────────────────────────────────────────────────────────────────

class SparkStructuredStreaming:
    """
    Real-time job data streaming pipeline.
    Consumes from Kafka, processes, enriches, and persists data.
    """

    def __init__(
        self,
        kafka_bootstrap: str = "localhost:9092",
        db_path: str = "./sql/jobs.db",
        app_name: str = "JobStreamingApp",
        checkpoint_dir: str = "./data/.checkpoints",
    ):
        """
        Initialize Spark Structured Streaming.

        Args:
            kafka_bootstrap: Kafka bootstrap server address
            db_path: Path to SQLite database
            app_name: Spark application name
            checkpoint_dir: Directory for streaming checkpoints
        """
        if not SPARK_AVAILABLE:
            raise RuntimeError("PySpark not available. Install with: pip install pyspark")

        self.kafka_bootstrap = kafka_bootstrap
        self.db_path = os.path.abspath(db_path)
        self.app_name = app_name
        self.checkpoint_dir = os.path.abspath(checkpoint_dir)
        os.makedirs(self.checkpoint_dir, exist_ok=True)

        # Dynamically set HADOOP_HOME and PATH for Windows to prevent winutils errors
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        hadoop_dir = os.path.join(base_dir, "hadoop")
        if os.path.exists(hadoop_dir):
            os.environ["HADOOP_HOME"] = hadoop_dir
            hadoop_bin = os.path.join(hadoop_dir, "bin")
            if hadoop_bin not in os.environ.get("PATH", ""):
                os.environ["PATH"] = hadoop_bin + os.pathsep + os.environ.get("PATH", "")

        # Create Spark session
        self.spark = SparkSession.builder \
            .appName(app_name) \
            .master("local[*]") \
            .config("spark.jars.packages", "org.apache.spark:spark-sql-kafka-0-10_2.13:4.1.1") \
            .config("spark.driver.host", "127.0.0.1") \
            .config("spark.driver.bindAddress", "127.0.0.1") \
            .config("spark.sql.shuffle.partitions", "4") \
            .config("spark.sql.streaming.checkpointLocation", self.checkpoint_dir) \
            .getOrCreate()

        logger.info(f"[Streaming] Spark session created: {app_name}")

    def _parse_kafka_message(self, df: DataFrame) -> DataFrame:
        """
        Parse JSON message from Kafka into DataFrame.

        Input schema:
          - key: ignored
          - value: JSON string

        Returns DataFrame with flattened columns.
        """
        # Parse JSON from value column
        parsed = df.select(
            F.from_json(F.col("value").cast("string"), KAFKA_SCHEMA).alias("data")
        ).select("data.*")

        return parsed

    def _enrich_data(self, df: DataFrame) -> DataFrame:
        """
        Enrich data with computed fields.
        - event_time: Parse timestamp string to timestamp
        - avg_salary: Calculate average salary
        - num_skills: Count number of skills
        - skill_level: Categorize salary as entry/mid/senior
        """
        enriched = df \
            .withColumn(
                "event_time",
                F.to_timestamp(F.col("timestamp"), "yyyy-MM-dd'T'HH:mm:ss")
            ) \
            .withColumn(
                "avg_salary",
                (F.col("salary_min") + F.col("salary_max")) / 2
            ) \
            .withColumn(
                "num_skills",
                F.size(F.col("skills"))
            ) \
            .withColumn(
                "salary_level",
                F.when(F.col("avg_salary") < 80000, "Entry")
                    .when(F.col("avg_salary") < 120000, "Mid")
                    .otherwise("Senior")
            )

        return enriched

    def _calculate_trending_skills(self, df: DataFrame) -> DataFrame:
        """
        Calculate trending skills using window functions.
        Window: last 1 hour, updated every 10 minutes.
        """
        # Explode skills array into separate rows
        skills_df = df.select(
            "event_time",
            F.explode(F.col("skills")).alias("skill")
        )

        # In Structured Streaming, we use withWatermark and window() for sliding aggregates
        trending = skills_df \
            .withWatermark("event_time", "1 hour") \
            .groupBy(
                F.window(F.col("event_time"), "1 hour", "10 minutes"),
                F.col("skill")
            ) \
            .count() \
            .select(
                F.col("window.end").alias("event_time"),
                F.col("skill"),
                F.col("count").alias("skill_count")
            )

        return trending

    def _write_to_sqlite(self, batch_df: DataFrame, batch_id: int):
        """
        Write batch to SQLite database.
        Called for each micro-batch.
        """
        try:
            # Convert to Pandas for easier SQLite write
            pandas_df = batch_df.toPandas()

            if len(pandas_df) == 0:
                logger.info(f"[Batch {batch_id}] No records to persist")
                return

            conn = sqlite3.connect(self.db_path)
            try:
                # Insert into jobs table
                for _, row in pandas_df.iterrows():
                    skills_str = ", ".join(row.get("skills", []) or [])
                    conn.execute(
                        """INSERT OR IGNORE INTO jobs
                           (title, company, location, skills, salary_min, salary_max, source)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (
                            row["title"],
                            row["company"],
                            row["location"],
                            skills_str,
                            int(row.get("salary_min", 0)),
                            int(row.get("salary_max", 0)),
                            "kafka_stream",
                        )
                    )

                conn.commit()
                logger.info(f"[Batch {batch_id}] Persisted {len(pandas_df)} records to SQLite")
            finally:
                conn.close()
        except Exception as e:
            logger.error(f"[Batch {batch_id}] Error writing to SQLite: {e}")

    def _write_trending_to_sqlite(self, batch_df: DataFrame, batch_id: int):
        """Write trending skills to SQLite."""
        try:
            pandas_df = batch_df.toPandas()
            if len(pandas_df) == 0:
                return

            conn = sqlite3.connect(self.db_path)
            try:
                for _, row in pandas_df.iterrows():
                    conn.execute(
                        """INSERT INTO trending_skills
                           (skill, count, window_end, recorded_at)
                           VALUES (?, ?, ?, ?)""",
                        (
                            row["skill"],
                            int(row.get("skill_count", 0)),
                            row["event_time"].isoformat() if hasattr(row["event_time"], 'isoformat') else str(row["event_time"]),
                            datetime.now(timezone.utc).isoformat(),
                        )
                    )
                conn.commit()
                logger.info(f"[Batch {batch_id}] Persisted {len(pandas_df)} trending skills")
            finally:
                conn.close()
        except Exception as e:
            logger.error(f"[Batch {batch_id}] Error writing trending skills: {e}")

    def start(self, query_name: str = "job_streaming", trigger_interval: str = "10 seconds"):
        """
        Start the streaming pipeline.

        Args:
            query_name: Name of the streaming query
            trigger_interval: Trigger interval for micro-batches (e.g., "10 seconds", "1 minute")
        """
        logger.info(f"[Streaming] Starting {query_name}...")

        try:
            # Read from Kafka
            df = self.spark \
                .readStream \
                .format("kafka") \
                .option("kafka.bootstrap.servers", self.kafka_bootstrap) \
                .option("subscribe", "new_jobs,updated_jobs,expired_jobs") \
                .option("startingOffsets", "latest") \
                .load()

            logger.info("[Streaming] Connected to Kafka")

            # Parse and enrich
            parsed = self._parse_kafka_message(df)
            enriched = self._enrich_data(parsed)

            # Calculate trending skills
            trending = self._calculate_trending_skills(enriched)

            # Write main stream to SQLite
            query1 = enriched \
                .writeStream \
                .option("checkpointLocation", os.path.join(self.checkpoint_dir, "main")) \
                .trigger(processingTime=trigger_interval) \
                .foreachBatch(self._write_to_sqlite) \
                .start()

            logger.info("[Streaming] Main stream started")

            # Write trending skills to SQLite
            query2 = trending \
                .writeStream \
                .option("checkpointLocation", os.path.join(self.checkpoint_dir, "trending")) \
                .trigger(processingTime=trigger_interval) \
                .foreachBatch(self._write_trending_to_sqlite) \
                .start()

            logger.info("[Streaming] Trending skills stream started")

            # Await termination
            self.spark.streams.awaitAnyTermination()

        except Exception as e:
            logger.error(f"[Streaming] Error: {e}", exc_info=True)
        finally:
            self.spark.stop()
            logger.info("[Streaming] Spark session stopped")

    def stop(self):
        """Stop the streaming pipeline."""
        try:
            self.spark.streams.stop()
            logger.info("[Streaming] All queries stopped")
        except Exception as e:
            logger.error(f"[Streaming] Error stopping: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# Main / CLI
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Spark Structured Streaming for job data")
    parser.add_argument(
        "--kafka",
        default="localhost:9092",
        help="Kafka bootstrap server (default: localhost:9092)"
    )
    parser.add_argument(
        "--db",
        default="./sql/jobs.db",
        help="SQLite database path (default: ./sql/jobs.db)"
    )
    parser.add_argument(
        "--trigger",
        default="10 seconds",
        help="Streaming trigger interval (default: 10 seconds)"
    )

    args = parser.parse_args()

    print("\n" + "="*60)
    print("  Week 3 - Spark Structured Streaming Pipeline")
    print("="*60)
    print(f"  Kafka:           {args.kafka}")
    print(f"  Database:        {args.db}")
    print(f"  Trigger:         {args.trigger}")
    print("="*60)
    print("  Press Ctrl+C to stop\n")

    streaming = SparkStructuredStreaming(
        kafka_bootstrap=args.kafka,
        db_path=args.db,
    )
    streaming.start(trigger_interval=args.trigger)
