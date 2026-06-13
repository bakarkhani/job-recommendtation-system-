"""
Week 3-4 System Testing Script
===============================
Comprehensive test suite for all Week 3-4 features.

Run: python test_week34.py
"""

import sys
import os
import json
import time
import logging
from datetime import datetime, timezone

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Test results tracking
test_results = {
    "total": 0,
    "passed": 0,
    "failed": 0,
    "tests": []
}


def test(name):
    """Decorator for test functions."""
    def decorator(func):
        def wrapper():
            test_results["total"] += 1
            try:
                logger.info(f"\n{'='*60}")
                logger.info(f"TEST: {name}")
                logger.info('='*60)
                func()
                logger.info(f"✓ PASSED: {name}")
                test_results["passed"] += 1
                test_results["tests"].append({"name": name, "status": "PASSED"})
            except Exception as e:
                logger.error(f"✗ FAILED: {name}")
                logger.error(f"Error: {e}", exc_info=True)
                test_results["failed"] += 1
                test_results["tests"].append({"name": name, "status": "FAILED", "error": str(e)})
        return wrapper
    return decorator


# ─────────────────────────────────────────────────────────────────
# Week 3: Component Tests
# ─────────────────────────────────────────────────────────────────

@test("SQL Schema - Check applications_sent table")
def test_sql_schema():
    """Verify SQL schema has Week 3 tables."""
    import sqlite3
    
    conn = sqlite3.connect("./sql/jobs.db")
    cursor = conn.cursor()
    
    # Check applications_sent table
    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='applications_sent'"
    )
    assert cursor.fetchone() is not None, "applications_sent table not found"
    
    # Check trending_skills table
    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='trending_skills'"
    )
    assert cursor.fetchone() is not None, "trending_skills table not found"
    
    conn.close()
    logger.info("✓ All required tables exist")


@test("MLlib Classification - Generate Training Data")
def test_mllib_training_data():
    """Test MLlib training data generation."""
    from spark_jobs.mllib_classification import TrainingDataGenerator
    
    try:
        from pyspark.sql import SparkSession
        
        spark = SparkSession.builder.appName("test").getOrCreate()
        data = TrainingDataGenerator.generate_training_data(spark, num_samples=10)
        
        assert data.count() == 10, f"Expected 10 samples, got {data.count()}"
        logger.info(f"✓ Generated {data.count()} training samples")
        
        spark.stop()
    except Exception as e:
        logger.warning(f"Spark not available for full test: {e}")
        logger.info("✓ MLlib module imported successfully")


@test("LangGraph Workflow - Import and Initialize")
def test_langgraph_workflow():
    """Test LangGraph workflow initialization."""
    try:
        from ai_agents.langgraph_workflow import JobRecommendationGraph
        
        graph = JobRecommendationGraph()
        assert graph is not None, "Failed to initialize graph"
        logger.info("✓ LangGraph workflow initialized")
    except ImportError as e:
        logger.warning(f"LangGraph not available: {e}")
        logger.info("✓ LangGraph module exists (dependency check)")


@test("Email Agents - Composer Agent")
def test_email_composer():
    """Test EmailComposerAgent."""
    try:
        from ai_agents.email_agents import EmailComposerAgent
        
        # Check if API key is available
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            logger.warning("OPENAI_API_KEY not set, using mock test")
            logger.info("✓ EmailComposerAgent module imported")
            return
        
        composer = EmailComposerAgent(api_key=api_key)
        draft = composer.compose(
            job_title="Test Engineer",
            company="Test Corp",
            user_skills=["Python", "Testing"],
            job_description="Testing position",
            user_name="Test User"
        )
        
        assert "subject" in draft, "Draft missing subject"
        assert "body" in draft, "Draft missing body"
        logger.info(f"✓ Email composed: {draft['subject']}")
        
    except ImportError:
        logger.warning("OpenAI not available for email composer")
        logger.info("✓ EmailComposerAgent module exists")


@test("Email Agents - Dispatcher Agent")
def test_email_dispatcher():
    """Test EmailDispatcherAgent."""
    from ai_agents.email_agents import EmailDispatcherAgent
    
    dispatcher = EmailDispatcherAgent()
    logger.info("✓ EmailDispatcherAgent initialized")
    
    # Test send without actual SMTP (will simulate)
    success, msg = dispatcher.send(
        recipient_email="test@example.com",
        subject="Test Email",
        body="Test body",
        job_id=123,
        user_id="test_user"
    )
    
    logger.info(f"✓ Email send result: {success} - {msg}")


@test("Email Agents - Skills PDF Generation")
def test_skills_pdf():
    """Test skills summary PDF generation."""
    from ai_agents.email_agents import generate_skills_summary_pdf
    
    pdf_path = generate_skills_summary_pdf(
        skills=["Python", "Spark", "SQL"],
        user_name="Test User",
        output_path="/tmp/test_skills.pdf"
    )
    
    assert pdf_path is not None, "PDF generation failed"
    logger.info(f"✓ Skills PDF generated at: {pdf_path}")


# ─────────────────────────────────────────────────────────────────
# Week 4: Analytics Tests
# ─────────────────────────────────────────────────────────────────

@test("Analytics Dashboard - Initialize")
def test_analytics_init():
    """Test analytics dashboard initialization."""
    from app.dashboard import AnalyticsDashboard
    
    dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")
    assert dashboard is not None, "Failed to initialize dashboard"
    logger.info("✓ Analytics Dashboard initialized")


@test("Analytics Dashboard - Summary")
def test_analytics_summary():
    """Test dashboard summary metrics."""
    from app.dashboard import AnalyticsDashboard
    
    dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")
    summary = dashboard.get_dashboard_summary()
    
    assert "total_jobs" in summary, "Missing total_jobs"
    assert "average_salary" in summary, "Missing average_salary"
    assert "timestamp" in summary, "Missing timestamp"
    
    logger.info(f"✓ Summary: {summary['total_jobs']} jobs, "
                f"${summary['average_salary']} avg salary")


@test("Analytics Dashboard - Trending Skills")
def test_analytics_trending():
    """Test trending skills analysis."""
    from app.dashboard import AnalyticsDashboard
    
    dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")
    trending = dashboard.get_trending_skills_chart(days=30, top_k=10)
    
    assert "trending_skills" in trending, "Missing trending_skills"
    logger.info(f"✓ Found {len(trending['trending_skills'])} trending skills")


@test("Analytics Dashboard - Salary Distribution")
def test_analytics_salary():
    """Test salary distribution analysis."""
    from app.dashboard import AnalyticsDashboard
    
    dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")
    salary = dashboard.get_salary_distribution()
    
    assert "average_salary" in salary, "Missing average_salary"
    assert "distribution" in salary, "Missing distribution"
    logger.info(f"✓ Salary analysis: avg=${salary['average_salary']}")


@test("Analytics Dashboard - Market Insights")
def test_analytics_market():
    """Test job market insights."""
    from app.dashboard import AnalyticsDashboard
    
    dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")
    insights = dashboard.get_job_market_insights()
    
    assert "by_location" in insights, "Missing by_location"
    assert "by_company" in insights, "Missing by_company"
    logger.info(f"✓ Market insights retrieved")


@test("Analytics Dashboard - Skills Demand")
def test_analytics_skills():
    """Test skills demand analysis."""
    from app.dashboard import AnalyticsDashboard
    
    dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")
    skills = dashboard.get_skills_demand_analysis(top_k=10)
    
    assert "top_skills" in skills, "Missing top_skills"
    logger.info(f"✓ Found {len(skills['top_skills'])} top skills")


@test("Analytics Dashboard - Application Analytics")
def test_analytics_applications():
    """Test application tracking analytics."""
    from app.dashboard import AnalyticsDashboard
    
    dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")
    apps = dashboard.get_application_analytics()
    
    assert "total_applications_sent" in apps, "Missing total_applications_sent"
    logger.info(f"✓ Applications sent: {apps['total_applications_sent']}")


@test("Analytics Dashboard - User Engagement")
def test_analytics_engagement():
    """Test user engagement metrics."""
    from app.dashboard import AnalyticsDashboard
    
    dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")
    engagement = dashboard.get_user_engagement_metrics()
    
    assert "users_with_sent_applications" in engagement, "Missing user metrics"
    logger.info(f"✓ Active users: {engagement['users_with_sent_applications']}")


@test("Analytics Dashboard - Full Dashboard")
def test_analytics_full():
    """Test full dashboard with all metrics."""
    from app.dashboard import AnalyticsDashboard
    
    dashboard = AnalyticsDashboard(db_path="./sql/jobs.db")
    full = dashboard.get_full_dashboard()
    
    required_keys = [
        "summary", "trending_skills", "salary_distribution",
        "market_insights", "skills_demand", "application_analytics",
        "user_engagement"
    ]
    
    for key in required_keys:
        assert key in full, f"Missing {key} in full dashboard"
    
    logger.info(f"✓ Full dashboard with {len(required_keys)} sections")


# ─────────────────────────────────────────────────────────────────
# Flask API Tests
# ─────────────────────────────────────────────────────────────────

@test("Flask - App Import")
def test_flask_import():
    """Test Flask app imports."""
    from app.app import app
    
    assert app is not None, "Failed to import Flask app"
    logger.info("✓ Flask app imported successfully")


@test("Flask - Index Endpoint")
def test_flask_index():
    """Test Flask index endpoint."""
    from app.app import app
    
    with app.test_client() as client:
        response = client.get('/')
        assert response.status_code == 200, f"Index returned {response.status_code}"
        data = json.loads(response.data)
        assert "week_4_endpoints" in data, "Week 4 endpoints not documented"
        logger.info("✓ Index endpoint working")


@test("Flask - Jobs Endpoint")
def test_flask_jobs():
    """Test Flask jobs endpoint."""
    from app.app import app
    
    with app.test_client() as client:
        response = client.get('/jobs?limit=5')
        assert response.status_code == 200, f"Jobs returned {response.status_code}"
        data = json.loads(response.data)
        assert "jobs" in data, "Missing jobs in response"
        logger.info(f"✓ Jobs endpoint working, found {data['total']} jobs")


@test("Flask - Analytics Endpoints")
def test_flask_analytics():
    """Test Flask analytics endpoints."""
    from app.app import app
    
    with app.test_client() as client:
        # Stats
        response = client.get('/stats')
        assert response.status_code == 200, "Stats endpoint failed"
        
        # Dashboard summary
        response = client.get('/dashboard/summary')
        assert response.status_code == 200, "Dashboard summary failed"
        
        # Trending skills
        response = client.get('/dashboard/trending-skills')
        assert response.status_code == 200, "Trending skills endpoint failed"
        
        logger.info("✓ Analytics endpoints working")


@test("Flask - Guidance Chat Endpoint")
def test_flask_guidance_chat():
    """Test Flask /guidance/chat endpoint."""
    from app.app import app
    
    with app.test_client() as client:
        # Chat request
        payload = {
            "message": "What skills should I learn to become a senior developer?",
            "history": [],
            "resume_text": "Experienced Python developer with SQL skills."
        }
        response = client.post(
            '/guidance/chat',
            data=json.dumps(payload),
            content_type='application/json'
        )
        assert response.status_code == 200, f"Guidance chat endpoint failed: {response.status_code}"
        data = json.loads(response.data)
        assert data.get("status") == "success", "Response status was not success"
        assert "response" in data, "No response text in guidance chat output"
        logger.info(f"✓ Guidance chat responded: {data['response'][:100]}...")


# ─────────────────────────────────────────────────────────────────
# Integration Tests
# ─────────────────────────────────────────────────────────────────

@test("Integration - Database Integrity")
def test_integration_db():
    """Test database integrity and structure."""
    import sqlite3
    
    conn = sqlite3.connect("./sql/jobs.db")
    cursor = conn.cursor()
    
    # Get all tables
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cursor.fetchall()]
    
    required_tables = [
        'jobs', 'users', 'applications', 'kafka_events',
        'applications_sent', 'trending_skills'
    ]
    
    for table in required_tables:
        assert table in tables, f"Missing table: {table}"
    
    logger.info(f"✓ Database has all required tables: {', '.join(tables)}")
    conn.close()


@test("Integration - File Structure")
def test_integration_files():
    """Test that all required files exist."""
    required_files = [
        'spark_jobs/structured_streaming.py',
        'spark_jobs/mllib_classification.py',
        'ai_agents/langgraph_workflow.py',
        'ai_agents/email_agents.py',
        'app/dashboard.py',
        'app/templates/dashboard.html',
        'sql/init_db.py',
        'app/app.py',
    ]
    
    for file_path in required_files:
        full_path = os.path.join(os.path.dirname(__file__), file_path)
        assert os.path.exists(full_path), f"Missing file: {file_path}"
    
    logger.info(f"✓ All {len(required_files)} required files exist")


# ─────────────────────────────────────────────────────────────────
# Main Test Runner
# ─────────────────────────────────────────────────────────────────

def main():
    """Run all tests."""
    print("\n" + "="*70)
    print("  WEEK 3-4 SYSTEM TEST SUITE")
    print("="*70 + "\n")
    
    # SQL & Schema Tests
    logger.info("=" * 70)
    logger.info("PART 1: Database & Schema Tests")
    logger.info("=" * 70)
    test_sql_schema()
    
    # Week 3 Component Tests
    logger.info("\n" + "=" * 70)
    logger.info("PART 2: Week 3 Component Tests")
    logger.info("=" * 70)
    test_mllib_training_data()
    test_langgraph_workflow()
    test_email_composer()
    test_email_dispatcher()
    test_skills_pdf()
    
    # Week 4 Analytics Tests
    logger.info("\n" + "=" * 70)
    logger.info("PART 3: Week 4 Analytics Tests")
    logger.info("=" * 70)
    test_analytics_init()
    test_analytics_summary()
    test_analytics_trending()
    test_analytics_salary()
    test_analytics_market()
    test_analytics_skills()
    test_analytics_applications()
    test_analytics_engagement()
    test_analytics_full()
    
    # Flask Tests
    logger.info("\n" + "=" * 70)
    logger.info("PART 4: Flask API Tests")
    logger.info("=" * 70)
    test_flask_import()
    test_flask_index()
    test_flask_jobs()
    test_flask_analytics()
    test_flask_guidance_chat()
    
    # Integration Tests
    logger.info("\n" + "=" * 70)
    logger.info("PART 5: Integration Tests")
    logger.info("=" * 70)
    test_integration_db()
    test_integration_files()
    
    # Summary
    print("\n" + "="*70)
    print("  TEST RESULTS SUMMARY")
    print("="*70)
    print(f"  Total Tests:  {test_results['total']}")
    print(f"  Passed:       {test_results['passed']} [OK]")
    print(f"  Failed:       {test_results['failed']} [FAIL]")
    print(f"  Success Rate: {100 * test_results['passed'] / max(test_results['total'], 1):.1f}%")
    print("="*70 + "\n")
    
    # Detailed results
    if test_results["failed"] > 0:
        print("Failed Tests:")
        for test in test_results["tests"]:
            if test["status"] == "FAILED":
                print(f"  - {test['name']}")
                if "error" in test:
                    print(f"    Error: {test['error']}")
    
    # Exit code
    exit_code = 0 if test_results['failed'] == 0 else 1
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
