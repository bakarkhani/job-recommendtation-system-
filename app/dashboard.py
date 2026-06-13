"""
Week 4 – Analytics Dashboard Backend
====================================
Comprehensive analytics dashboard for job market insights:
- Real-time trending metrics
- Job market analysis
- Skills demand analysis
- Salary trends
- Application tracking
- User engagement metrics

Usage:
  dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")
  metrics = dashboard.get_dashboard_summary()
  skills_chart = dashboard.get_trending_skills_chart(days=30)
  market_data = dashboard.get_market_insights()

Architecture:
  Analytics queries (SQL + Spark)
    ↓
  Data aggregation & formatting
    ↓
  Dashboard metrics (JSON)
    ↓
  API endpoints / Frontend visualization
"""

import os
import logging
import sqlite3
import json
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta, timezone
from collections import defaultdict, Counter

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    from pyspark.sql import SparkSession, DataFrame
    from pyspark.sql import functions as F
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
# Analytics Dashboard Engine
# ─────────────────────────────────────────────────────────────────────────────

class AnalyticsDashboard:
    """
    Comprehensive analytics dashboard for job market insights.
    """

    def __init__(self, db_path: str = "./sql/jobs.db"):
        """
        Initialize Analytics Dashboard.

        Args:
            db_path: Path to SQLite database
        """
        self.db_path = os.path.abspath(db_path)
        logger.info(f"[Dashboard] Initialized with DB: {self.db_path}")

    def get_db(self):
        """Get database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # ─────────────────────────────────────────────────────────────────────────
    # Core Dashboard Metrics
    # ─────────────────────────────────────────────────────────────────────────

    def get_dashboard_summary(self) -> Dict[str, Any]:
        """Get high-level dashboard summary."""
        logger.info("[Dashboard] Computing summary...")

        conn = self.get_db()
        try:
            # Total jobs
            total_jobs = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

            # Total applications sent
            total_apps = conn.execute(
                "SELECT COUNT(*) FROM applications_sent"
            ).fetchone()[0]

            # Average salary
            avg_salary = conn.execute(
                "SELECT AVG((salary_min + salary_max) / 2.0) FROM jobs WHERE salary_min > 0"
            ).fetchone()[0] or 0

            # Top location
            top_location = conn.execute(
                """SELECT location, COUNT(*) as count FROM jobs 
                   GROUP BY location ORDER BY count DESC LIMIT 1"""
            ).fetchone()

            # Top company
            top_company = conn.execute(
                """SELECT company, COUNT(*) as count FROM jobs 
                   GROUP BY company ORDER BY count DESC LIMIT 1"""
            ).fetchone()

            # Salary range
            salary_min = conn.execute(
                "SELECT MIN(salary_min) FROM jobs WHERE salary_min > 0"
            ).fetchone()[0] or 0

            salary_max = conn.execute(
                "SELECT MAX(salary_max) FROM jobs"
            ).fetchone()[0] or 0

            return {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "total_jobs": total_jobs,
                "total_applications_sent": total_apps,
                "average_salary": round(float(avg_salary), 2),
                "salary_range": {
                    "min": round(float(salary_min), 2),
                    "max": round(float(salary_max), 2),
                },
                "top_location": {
                    "name": top_location[0] if top_location else "N/A",
                    "count": top_location[1] if top_location else 0,
                },
                "top_company": {
                    "name": top_company[0] if top_company else "N/A",
                    "count": top_company[1] if top_company else 0,
                },
            }

        finally:
            conn.close()

    def get_trending_skills_chart(self, days: int = 30, top_k: int = 20) -> Dict[str, Any]:
        """
        Get trending skills over past N days.
        """
        logger.info(f"[Dashboard] Computing trending skills for past {days} days...")

        conn = self.get_db()
        try:
            since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

            # Get all job postings from the period
            jobs = conn.execute(
                """SELECT skills FROM jobs 
                   WHERE created_at >= ? OR created_at IS NULL""",
                (since,)
            ).fetchall()

            # Count skill occurrences
            skill_counts = Counter()
            for row in jobs:
                skills = row['skills'].split(', ') if row['skills'] else []
                skill_counts.update([s.strip() for s in skills if s.strip()])

            top_skills = skill_counts.most_common(top_k)

            return {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "period_days": days,
                "total_skills": len(skill_counts),
                "trending_skills": [
                    {
                        "skill": skill,
                        "count": count,
                        "percentage": round(100 * count / sum(dict(skill_counts).values()), 2)
                    }
                    for skill, count in top_skills
                ],
            }

        finally:
            conn.close()

    def get_salary_distribution(self, role: Optional[str] = None) -> Dict[str, Any]:
        """
        Get salary distribution, optionally filtered by role.
        """
        logger.info(f"[Dashboard] Computing salary distribution (role={role})...")

        conn = self.get_db()
        try:
            if role:
                jobs = conn.execute(
                    "SELECT salary_min, salary_max FROM jobs WHERE title LIKE ? AND salary_min > 0",
                    (f"%{role}%",)
                ).fetchall()
            else:
                jobs = conn.execute(
                    "SELECT salary_min, salary_max FROM jobs WHERE salary_min > 0"
                ).fetchall()

            salaries = [
                (row['salary_min'] + row['salary_max']) / 2
                for row in jobs
            ]

            if not salaries:
                return {
                    "role": role or "All",
                    "count": 0,
                    "distribution": [],
                }

            # Create salary buckets (50k ranges)
            buckets = defaultdict(int)
            for salary in salaries:
                bucket = int(salary / 50000) * 50000
                buckets[bucket] += 1

            sorted_buckets = sorted(buckets.items())

            return {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "role": role or "All",
                "total_jobs": len(salaries),
                "average_salary": round(sum(salaries) / len(salaries), 2),
                "median_salary": round(sorted(salaries)[len(salaries)//2], 2),
                "min_salary": round(min(salaries), 2),
                "max_salary": round(max(salaries), 2),
                "distribution": [
                    {
                        "range_min": bucket,
                        "range_max": bucket + 50000,
                        "count": count,
                    }
                    for bucket, count in sorted_buckets
                ],
            }

        finally:
            conn.close()

    def get_job_market_insights(self) -> Dict[str, Any]:
        """Get comprehensive job market insights."""
        logger.info("[Dashboard] Computing market insights...")

        conn = self.get_db()
        try:
            # By location
            by_location = conn.execute(
                """SELECT location, COUNT(*) as count 
                   FROM jobs GROUP BY location ORDER BY count DESC LIMIT 10"""
            ).fetchall()

            # By company
            by_company = conn.execute(
                """SELECT company, COUNT(*) as count 
                   FROM jobs GROUP BY company ORDER BY count DESC LIMIT 10"""
            ).fetchall()

            # By salary level (entry/mid/senior)
            salary_stats = conn.execute(
                """SELECT 
                   CASE 
                       WHEN (salary_min + salary_max) / 2 < 80000 THEN 'Entry Level'
                       WHEN (salary_min + salary_max) / 2 < 120000 THEN 'Mid Level'
                       ELSE 'Senior Level'
                   END as level,
                   COUNT(*) as count,
                   AVG((salary_min + salary_max) / 2) as avg_salary
                   FROM jobs WHERE salary_min > 0
                   GROUP BY level"""
            ).fetchall()

            return {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "by_location": [
                    {"location": row['location'], "count": row['count']}
                    for row in by_location
                ],
                "by_company": [
                    {"company": row['company'], "count": row['count']}
                    for row in by_company
                ],
                "by_salary_level": [
                    {
                        "level": row['level'],
                        "count": row['count'],
                        "average_salary": round(float(row['avg_salary']), 2)
                    }
                    for row in salary_stats
                ],
            }

        finally:
            conn.close()

    def get_skills_demand_analysis(self, top_k: int = 30) -> Dict[str, Any]:
        """
        Analyze skill demand across all jobs.
        """
        logger.info(f"[Dashboard] Analyzing skill demand...")

        conn = self.get_db()
        try:
            jobs = conn.execute("SELECT skills FROM jobs").fetchall()

            skill_counts = Counter()
            skill_salary = defaultdict(list)

            for row in jobs:
                skills = row['skills'].split(', ') if row['skills'] else []
                skill_counts.update([s.strip() for s in skills if s.strip()])

            # Get top skills
            top_skills = skill_counts.most_common(top_k)

            return {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "total_unique_skills": len(skill_counts),
                "top_skills": [
                    {
                        "skill": skill,
                        "demand": count,
                        "percentage": round(100 * count / len(jobs), 2) if jobs else 0,
                    }
                    for skill, count in top_skills
                ],
            }

        finally:
            conn.close()

    def get_application_analytics(self) -> Dict[str, Any]:
        """Get application tracking analytics."""
        logger.info("[Dashboard] Computing application analytics...")

        conn = self.get_db()
        try:
            # Total sent
            total_sent = conn.execute(
                "SELECT COUNT(*) FROM applications_sent"
            ).fetchone()[0]

            # By user
            by_user = conn.execute(
                """SELECT user_id, COUNT(*) as count 
                   FROM applications_sent GROUP BY user_id ORDER BY count DESC LIMIT 10"""
            ).fetchall()

            # By job (most applied to)
            by_job = conn.execute(
                """SELECT j.title, COUNT(*) as count 
                   FROM applications_sent a 
                   JOIN jobs j ON a.job_id = j.id 
                   GROUP BY a.job_id ORDER BY count DESC LIMIT 10"""
            ).fetchall()

            # By company (most applied to)
            by_company = conn.execute(
                """SELECT j.company, COUNT(*) as count 
                   FROM applications_sent a 
                   JOIN jobs j ON a.job_id = j.id 
                   GROUP BY j.company ORDER BY count DESC LIMIT 10"""
            ).fetchall()

            # Daily stats (last 30 days)
            daily_stats = conn.execute(
                """SELECT DATE(sent_at) as date, COUNT(*) as count 
                   FROM applications_sent 
                   WHERE sent_at >= datetime('now', '-30 days') 
                   GROUP BY DATE(sent_at) ORDER BY date"""
            ).fetchall()

            return {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "total_applications_sent": total_sent,
                "by_user": [
                    {"user_id": row['user_id'], "count": row['count']}
                    for row in by_user
                ],
                "by_job": [
                    {"job_title": row['title'], "count": row['count']}
                    for row in by_job
                ],
                "by_company": [
                    {"company": row['company'], "count": row['count']}
                    for row in by_company
                ],
                "daily_stats_30d": [
                    {"date": row['date'], "count": row['count']}
                    for row in daily_stats
                ],
            }

        finally:
            conn.close()

    def get_user_engagement_metrics(self) -> Dict[str, Any]:
        """Get user engagement metrics."""
        logger.info("[Dashboard] Computing user engagement...")

        conn = self.get_db()
        try:
            # Total unique users with uploads/applications
            uploaded_users = conn.execute(
                "SELECT COUNT(DISTINCT user_id) FROM applications"
            ).fetchone()[0]

            sent_apps_users = conn.execute(
                "SELECT COUNT(DISTINCT user_id) FROM applications_sent"
            ).fetchone()[0]

            # Average applications per user
            avg_apps = conn.execute(
                """SELECT AVG(app_count) FROM 
                   (SELECT user_id, COUNT(*) as app_count 
                    FROM applications_sent GROUP BY user_id)"""
            ).fetchone()[0] or 0

            # Most active user
            most_active = conn.execute(
                """SELECT user_id, COUNT(*) as count FROM applications_sent 
                   GROUP BY user_id ORDER BY count DESC LIMIT 1"""
            ).fetchone()

            return {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "users_with_uploads": uploaded_users,
                "users_with_sent_applications": sent_apps_users,
                "average_applications_per_user": round(float(avg_apps), 2),
                "most_active_user": {
                    "user_id": most_active[0] if most_active else "N/A",
                    "applications_sent": most_active[1] if most_active else 0,
                },
            }

        finally:
            conn.close()

    def get_full_dashboard(self) -> Dict[str, Any]:
        """Get complete dashboard with all metrics."""
        logger.info("[Dashboard] Computing full dashboard...")

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "summary": self.get_dashboard_summary(),
            "trending_skills": self.get_trending_skills_chart(days=30, top_k=20),
            "salary_distribution": self.get_salary_distribution(),
            "market_insights": self.get_job_market_insights(),
            "skills_demand": self.get_skills_demand_analysis(top_k=30),
            "application_analytics": self.get_application_analytics(),
            "user_engagement": self.get_user_engagement_metrics(),
        }


# ─────────────────────────────────────────────────────────────────────────────
# Main / CLI
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import json

    print("\n" + "="*60)
    print("  Week 4 - Analytics Dashboard Backend")
    print("="*60 + "\n")

    dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")

    # Get full dashboard
    full_dashboard = dashboard.get_full_dashboard()

    print("Full Dashboard:")
    print(json.dumps(full_dashboard, indent=2, default=str))

    print("\n" + "="*60)
    print("  Dashboard Summary")
    print("="*60 + "\n")

    print(json.dumps(full_dashboard["summary"], indent=2, default=str))
