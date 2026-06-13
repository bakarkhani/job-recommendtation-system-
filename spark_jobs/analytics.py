"""
Week 2 - SparkSQL Analytics & Insights
========================================
Runs analytical queries on job data using Apache Spark:
- Trending skills analysis
- Salary insights by role and location
- Job market trends
- Most in-demand roles
- Industry-wise hiring analysis

Usage:
  analytics = SparkAnalytics()
  trending = analytics.get_trending_skills(days=30)
  salary_stats = analytics.get_salary_insights(role="Data Engineer")
  market_trends = analytics.get_job_market_trends()
"""

import os
import logging
from typing import List, Dict, Optional, Any, Tuple
from datetime import datetime, timedelta

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import PySpark
try:
    from pyspark.sql import SparkSession, DataFrame, Window
    from pyspark.sql import functions as F
    from pyspark.sql.types import (
        StructType, StructField, StringType, IntegerType, DoubleType, DateType
    )
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False
    logger.warning("PySpark not available")


# ─────────────────────────────────────────────────────────────────────────────
# Spark Analytics Engine
# ─────────────────────────────────────────────────────────────────────────────

class SparkAnalytics:
    """
    Spark-based analytics engine for job market insights.
    Reads from SQLite database and performs distributed queries.
    """

    def __init__(self, db_path: str = "./sql/jobs.db", app_name: str = "JobAnalytics"):
        """
        Initialize Spark Analytics.

        Args:
            db_path: Path to SQLite database
            app_name: Spark application name
        """
        if not SPARK_AVAILABLE:
            raise RuntimeError("PySpark not available. Install with: pip install pyspark")

        self.db_path = os.path.abspath(db_path)
        self.app_name = app_name

        # Create Spark session
        self.spark = SparkSession.builder \
            .appName(app_name) \
            .config("spark.sql.shuffle.partitions", "4") \
            .getOrCreate()

        logger.info(f"[Analytics] Spark session created: {app_name}")
        self._load_data()

    def _load_data(self):
        """Load job data from SQLite into Spark DataFrames."""
        try:
            # JDBC URL for SQLite
            jdbc_url = f"jdbc:sqlite:{self.db_path}"
            
            # Alternative: Load via pandas + memory
            self._load_via_pandas()
            
        except Exception as e:
            logger.error(f"[Analytics] Data load failed: {e}")
            self.df_jobs = None

    def _load_via_pandas(self):
        """Load data via pandas (fallback if JDBC not available)."""
        try:
            import sqlite3
            import pandas as pd

            conn = sqlite3.connect(self.db_path)
            
            # Load jobs table
            df_jobs = pd.read_sql_query("SELECT * FROM jobs", conn)
            
            # Load kafka events for trend analysis
            df_events = pd.read_sql_query("SELECT * FROM kafka_events", conn)
            
            conn.close()

            # Convert pandas to Spark DataFrame
            self.df_jobs = self.spark.createDataFrame(df_jobs)
            self.df_events = self.spark.createDataFrame(df_events)

            logger.info(f"[Analytics] Loaded {self.df_jobs.count()} jobs from database")

        except Exception as e:
            logger.error(f"[Analytics] Pandas load failed: {e}")
            self.df_jobs = None

    def get_trending_skills(
        self,
        days: int = 30,
        top_k: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        Get trending skills over past N days.

        Args:
            days: Number of days to analyze
            top_k: Number of top skills to return

        Returns:
            List of trending skills with counts
        """
        if self.df_jobs is None:
            return []

        try:
            cutoff_date = (datetime.now() - timedelta(days=days)).isoformat()

            # Explode skills and count
            df_skills = self.df_jobs \
                .filter(F.col("posted_date") >= cutoff_date) \
                .select(F.explode(F.split(F.col("skills"), ", ")).alias("skill")) \
                .filter(F.col("skill").isNotNull() & (F.col("skill") != "")) \
                .groupBy("skill") \
                .count() \
                .orderBy(F.desc("count")) \
                .limit(top_k)

            results = [
                {
                    "skill": row["skill"],
                    "count": row["count"],
                    "rank": idx + 1,
                }
                for idx, row in enumerate(df_skills.collect())
            ]

            logger.info(f"[Analytics] Found {len(results)} trending skills (past {days} days)")
            return results

        except Exception as e:
            logger.error(f"[Analytics] Trending skills query failed: {e}")
            return []

    def get_salary_insights(
        self,
        role: Optional[str] = None,
        location: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Get salary statistics by role and/or location.

        Args:
            role: Job role filter (optional)
            location: Location filter (optional)

        Returns:
            Salary statistics
        """
        if self.df_jobs is None:
            return {}

        try:
            df = self.df_jobs

            # Apply filters
            if role:
                df = df.filter(F.col("title").contains(role))
            if location:
                df = df.filter(F.col("location") == location)

            # Calculate statistics
            stats = df.filter(
                F.col("salary_min").isNotNull() & F.col("salary_max").isNotNull()
            ).agg(
                F.avg(F.col("salary_min")).alias("avg_min"),
                F.avg(F.col("salary_max")).alias("avg_max"),
                F.min(F.col("salary_min")).alias("min_salary"),
                F.max(F.col("salary_max")).alias("max_salary"),
                F.count("id").alias("job_count"),
                F.stddev(F.col("salary_max")).alias("salary_stddev"),
            ).collect()[0]

            result = {
                "filter": {
                    "role": role,
                    "location": location,
                },
                "statistics": {
                    "avg_min_salary": round(stats["avg_min"] or 0, 2),
                    "avg_max_salary": round(stats["avg_max"] or 0, 2),
                    "min_salary": stats["min_salary"],
                    "max_salary": stats["max_salary"],
                    "salary_stddev": round(stats["salary_stddev"] or 0, 2),
                    "job_count": stats["job_count"],
                    "salary_range": f"${stats['min_salary']:,.0f} - ${stats['max_salary']:,.0f}",
                },
            }

            logger.info(f"[Analytics] Salary insights: {stats['job_count']} jobs")
            return result

        except Exception as e:
            logger.error(f"[Analytics] Salary insights query failed: {e}")
            return {}

    def get_most_demanded_roles(self, top_k: int = 10) -> List[Dict[str, Any]]:
        """
        Get most demanded job roles by posting frequency.

        Args:
            top_k: Number of top roles

        Returns:
            List of most demanded roles
        """
        if self.df_jobs is None:
            return []

        try:
            df_roles = self.df_jobs \
                .groupBy("title") \
                .agg(
                    F.count("id").alias("count"),
                    F.avg("salary_min").alias("avg_min_salary"),
                    F.avg("salary_max").alias("avg_max_salary"),
                    F.count_distinct("company").alias("unique_companies"),
                ) \
                .orderBy(F.desc("count")) \
                .limit(top_k)

            results = [
                {
                    "rank": idx + 1,
                    "role": row["title"],
                    "total_postings": row["count"],
                    "unique_companies": row["unique_companies"],
                    "avg_salary": round((row["avg_min_salary"] + row["avg_max_salary"]) / 2, 2),
                }
                for idx, row in enumerate(df_roles.collect())
            ]

            logger.info(f"[Analytics] Found {len(results)} most demanded roles")
            return results

        except Exception as e:
            logger.error(f"[Analytics] Most demanded roles query failed: {e}")
            return []

    def get_location_insights(self, top_k: int = 15) -> List[Dict[str, Any]]:
        """
        Get job market insights by location.

        Args:
            top_k: Number of top locations

        Returns:
            Location-wise statistics
        """
        if self.df_jobs is None:
            return []

        try:
            df_locations = self.df_jobs \
                .groupBy("location") \
                .agg(
                    F.count("id").alias("job_count"),
                    F.countDistinct("company").alias("unique_companies"),
                    F.avg("salary_max").alias("avg_salary"),
                ) \
                .orderBy(F.desc("job_count")) \
                .limit(top_k)

            results = [
                {
                    "rank": idx + 1,
                    "location": row["location"],
                    "total_jobs": row["job_count"],
                    "unique_companies": row["unique_companies"],
                    "avg_salary": round(row["avg_salary"] or 0, 2),
                }
                for idx, row in enumerate(df_locations.collect())
            ]

            logger.info(f"[Analytics] Found {len(results)} top locations")
            return results

        except Exception as e:
            logger.error(f"[Analytics] Location insights query failed: {e}")
            return []

    def get_skills_by_role(self, role: str) -> List[Dict[str, Any]]:
        """
        Get most common skills required for a specific role.

        Args:
            role: Job role title

        Returns:
            Skills required for role with frequency
        """
        if self.df_jobs is None:
            return []

        try:
            df_role_skills = self.df_jobs \
                .filter(F.col("title").contains(role)) \
                .select(F.explode(F.split(F.col("skills"), ", ")).alias("skill")) \
                .filter(F.col("skill").isNotNull() & (F.col("skill") != "")) \
                .groupBy("skill") \
                .count() \
                .orderBy(F.desc("count")) \
                .limit(15)

            results = [
                {
                    "skill": row["skill"],
                    "frequency": row["count"],
                    "rank": idx + 1,
                }
                for idx, row in enumerate(df_role_skills.collect())
            ]

            logger.info(f"[Analytics] Found {len(results)} skills for role '{role}'")
            return results

        except Exception as e:
            logger.error(f"[Analytics] Skills by role query failed: {e}")
            return []

    def get_job_market_summary(self) -> Dict[str, Any]:
        """
        Get overall job market summary statistics.

        Returns:
            Market summary
        """
        if self.df_jobs is None:
            return {}

        try:
            total_jobs = self.df_jobs.count()
            
            stats = self.df_jobs.agg(
                F.countDistinct("company").alias("unique_companies"),
                F.countDistinct("location").alias("unique_locations"),
                F.countDistinct("title").alias("unique_roles"),
                F.avg("salary_max").alias("avg_salary"),
                F.min("posted_date").alias("earliest_date"),
                F.max("posted_date").alias("latest_date"),
            ).collect()[0]

            result = {
                "total_jobs": total_jobs,
                "unique_companies": stats["unique_companies"],
                "unique_locations": stats["unique_locations"],
                "unique_roles": stats["unique_roles"],
                "average_salary": round(stats["avg_salary"] or 0, 2),
                "data_span": {
                    "from": stats["earliest_date"],
                    "to": stats["latest_date"],
                },
            }

            logger.info("[Analytics] Generated market summary")
            return result

        except Exception as e:
            logger.error(f"[Analytics] Market summary query failed: {e}")
            return {}

    def get_company_insights(self, top_k: int = 15) -> List[Dict[str, Any]]:
        """
        Get insights about top hiring companies.

        Args:
            top_k: Number of top companies

        Returns:
            Company hiring statistics
        """
        if self.df_jobs is None:
            return []

        try:
            df_companies = self.df_jobs \
                .groupBy("company") \
                .agg(
                    F.count("id").alias("total_jobs"),
                    F.countDistinct("title").alias("unique_roles"),
                    F.countDistinct("location").alias("hiring_locations"),
                    F.avg("salary_max").alias("avg_salary"),
                ) \
                .orderBy(F.desc("total_jobs")) \
                .limit(top_k)

            results = [
                {
                    "rank": idx + 1,
                    "company": row["company"],
                    "total_jobs": row["total_jobs"],
                    "unique_roles": row["unique_roles"],
                    "hiring_locations": row["hiring_locations"],
                    "avg_salary": round(row["avg_salary"] or 0, 2),
                }
                for idx, row in enumerate(df_companies.collect())
            ]

            logger.info(f"[Analytics] Found {len(results)} top hiring companies")
            return results

        except Exception as e:
            logger.error(f"[Analytics] Company insights query failed: {e}")
            return []

    def close(self):
        """Stop Spark session."""
        if self.spark:
            self.spark.stop()
            logger.info("[Analytics] Spark session closed")
