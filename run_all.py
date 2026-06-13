"""
Week 1-2 – Run Everything
==========================
Convenience script that runs all Week 1 & 2 components in order.

Week 1: Foundation
- SQL database initialization
- Spark DataFrame loading
- Kafka producer/consumer setup
- Flask API server

Week 2: AI & Analytics
- Resume OCR parsing support added to Flask
- RAG engine with ChromaDB
- AutoGen agent integration
- SparkSQL advanced analytics
- Extended API endpoints

Usage:  python run_all.py

Order:
  1. Init SQLite database (create all tables)
  2. Generate synthetic dataset + load into Spark DataFrames + persist to DB
  3. Run Kafka producer (mock mode if Kafka not running)
  4. Run Kafka consumer (mock mode if Kafka not running)
  5. Start Flask API server (Ctrl+C to stop)
     - Includes Week 1: Jobs CRUD, basic stats
     - Includes Week 2: Resume upload, RAG matching, analytics
"""

import subprocess
import sys
import os

BASE = os.path.dirname(os.path.abspath(__file__))


def run(label: str, module: str):
    """Run a Python module and handle return codes."""
    print(f"\n{'='*60}")
    print(f"  {label}")
    print('='*60)
    result = subprocess.run(
        [sys.executable, os.path.join(BASE, module)],
        cwd=BASE
    )
    if result.returncode != 0:
        print(f"[ERROR] {label} exited with code {result.returncode}")


if __name__ == '__main__':
    print(f"\n{'='*60}")
    print("  BDA Week 1-2 – Full System Initialization")
    print('='*60)
    
    run("Step 1: Initialize Database",         "sql/init_db.py")
    run("Step 2: Spark DataFrame Loader",      "spark_jobs/spark_loader.py")
    run("Step 3: Kafka Producer (mock/real)",  "kafka_setup/producer.py")
    run("Step 4: Kafka Consumer (mock/real)",  "kafka_setup/consumer.py")

    print(f"\n{'='*60}")
    print("  Step 5: Flask API Server (Week 1 + 2)")
    print("  http://127.0.0.1:5000")
    print("  ")
    print("  Week 1 Endpoints:")
    print("    - GET  /jobs, /stats")
    print("    - POST /jobs")
    print("  ")
    print("  Week 2 Endpoints:")
    print("    - POST /resume/upload")
    print("    - POST /jobs/match (RAG)")
    print("    - GET  /analytics/trending-skills")
    print("    - GET  /analytics/salary-insights")
    print("  ")
    print("  Press Ctrl+C to stop.")
    print('='*60)
    
    subprocess.run([sys.executable, os.path.join(BASE, "app/app.py")], cwd=BASE)
