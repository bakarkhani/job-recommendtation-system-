"""
Task 1 — Data Loader Tests
===========================
Tests KaggleJobLoader: Kaggle CSV parsing, synthetic fallback,
and enhanced generator quality.

Run: python tests/test_task1_loader.py
"""

import sys
import os
import logging

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

test_results = {"total": 0, "passed": 0, "failed": 0, "tests": []}


def run_test(name, func):
    test_results["total"] += 1
    try:
        func()
        test_results["passed"] += 1
        test_results["tests"].append({"name": name, "status": "PASSED"})
        print(f"  [PASS] {name}")
    except Exception as e:
        test_results["failed"] += 1
        test_results["tests"].append({"name": name, "status": "FAILED", "error": str(e)})
        print(f"  [FAIL] {name}: {e}")


# ── Tests ──

def test_synthetic_fallback_returns_5000():
    """KaggleJobLoader with no CSV returns 5000 enhanced synthetic jobs."""
    from ai_agents.kaggle_loader import KaggleJobLoader
    loader = KaggleJobLoader(fallback_count=5000)
    jobs = loader.load()
    assert len(jobs) == 5000, f"Expected 5000, got {len(jobs)}"


def test_synthetic_jobs_have_all_columns():
    """Every generated job has the required 15 schema columns."""
    from ai_agents.kaggle_loader import KaggleJobLoader
    loader = KaggleJobLoader(fallback_count=100)
    jobs = loader.load()
    required = {"id", "title", "company", "location", "skills", "salary_min",
                "salary_max", "work_mode", "job_type", "experience_level",
                "description", "apply_url", "country", "source", "posted_date"}
    for job in jobs:
        missing = required - set(job.keys())
        assert not missing, f"Job {job.get('id')} missing columns: {missing}"


def test_work_mode_distribution():
    """Work modes roughly match 35% remote, 45% on-site, 20% hybrid."""
    from ai_agents.kaggle_loader import generate_enhanced_synthetic_jobs
    jobs = generate_enhanced_synthetic_jobs(5000)
    modes = {}
    for j in jobs:
        m = j["work_mode"]
        modes[m] = modes.get(m, 0) + 1
    total = len(jobs)
    remote_pct = modes.get("remote", 0) / total * 100
    onsite_pct = modes.get("on-site", 0) / total * 100
    hybrid_pct = modes.get("hybrid", 0) / total * 100
    print(f"\n    Work modes: remote={remote_pct:.1f}% onsite={onsite_pct:.1f}% hybrid={hybrid_pct:.1f}%")
    assert 25 < remote_pct < 45, f"remote % out of range: {remote_pct}"
    assert 35 < onsite_pct < 55, f"on-site % out of range: {onsite_pct}"
    assert 10 < hybrid_pct < 30, f"hybrid % out of range: {hybrid_pct}"


def test_salary_ranges_by_role():
    """Salary ranges fall within expected bounds per role family."""
    from ai_agents.kaggle_loader import generate_enhanced_synthetic_jobs
    jobs = generate_enhanced_synthetic_jobs(5000)
    for j in jobs:
        assert j["salary_min"] >= 50000, f"Salary min too low: {j['salary_min']}"
        assert j["salary_max"] <= 250000, f"Salary max too high: {j['salary_max']}"
        assert j["salary_min"] <= j["salary_max"], f"Salary inverted: {j['salary_min']}>{j['salary_max']}"


def test_experience_level_distribution():
    """Experience levels roughly match 20% junior, 50% mid, 25% senior, 5% lead."""
    from ai_agents.kaggle_loader import generate_enhanced_synthetic_jobs
    jobs = generate_enhanced_synthetic_jobs(5000)
    levels = {}
    for j in jobs:
        l = j["experience_level"]
        levels[l] = levels.get(l, 0) + 1
    total = len(jobs)
    junior_pct = levels.get("junior", 0) / total * 100
    mid_pct = levels.get("mid", 0) / total * 100
    senior_pct = levels.get("senior", 0) / total * 100
    lead_pct = levels.get("lead", 0) / total * 100
    print(f"\n    Exp levels: junior={junior_pct:.1f}% mid={mid_pct:.1f}% senior={senior_pct:.1f}% lead={lead_pct:.1f}%")
    assert 10 < junior_pct < 30, f"junior % out of range: {junior_pct}"
    assert 40 < mid_pct < 60, f"mid % out of range: {mid_pct}"
    assert 15 < senior_pct < 35, f"senior % out of range: {senior_pct}"
    assert 2 < lead_pct < 10, f"lead % out of range: {lead_pct}"


def test_skills_are_lists():
    """Skills field is always a list (not a string)."""
    from ai_agents.kaggle_loader import generate_enhanced_synthetic_jobs
    jobs = generate_enhanced_synthetic_jobs(500)
    for j in jobs:
        assert isinstance(j["skills"], list), f"skills not a list: {type(j['skills'])}"
        assert len(j["skills"]) > 0, "skills list is empty"


def test_parse_skills_handles_delimiters():
    """_parse_skills handles pipe, comma, semicolon delimiters."""
    from ai_agents.kaggle_loader import _parse_skills
    assert _parse_skills("Python|Java|SQL") == ["Python", "Java", "SQL"]
    assert _parse_skills("Python, Java, SQL") == ["Python", "Java", "SQL"]
    assert _parse_skills("Python; Java") == ["Python", "Java"]
    assert _parse_skills("") == []
    assert _parse_skills(None) == []


def test_infer_work_mode():
    """_infer_work_mode detects remote/hybrid/on-site."""
    from ai_agents.kaggle_loader import _infer_work_mode
    assert _infer_work_mode("Remote", "") == "remote"
    assert _infer_work_mode("San Francisco", "Software Engineer") == "on-site"
    assert _infer_work_mode("Hybrid - London", "") == "hybrid"
    assert _infer_work_mode("", "Senior Remote Developer") == "remote"


def test_infer_experience():
    """_infer_experience parses title keywords."""
    from ai_agents.kaggle_loader import _infer_experience
    assert _infer_experience("Senior Software Engineer") == "senior"
    assert _infer_experience("Junior Developer") == "junior"
    assert _infer_experience("Data Scientist") == "mid"
    assert _infer_experience("Lead Architect") == "senior"


def test_extract_country():
    """_extract_country extracts country code from location."""
    from ai_agents.kaggle_loader import _extract_country
    assert _extract_country("Berlin, Germany") == "DE"
    assert _extract_country("New York, USA") == "US"
    assert _extract_country("London, UK") == "UK"
    assert _extract_country("Toronto, Canada") == "CA"
    assert _extract_country("") == ""


def test_synthetic_generator_speed():
    """5000 jobs generated in <3 seconds."""
    import time
    from ai_agents.kaggle_loader import generate_enhanced_synthetic_jobs
    start = time.time()
    generate_enhanced_synthetic_jobs(5000)
    elapsed = time.time() - start
    print(f"\n    5000 jobs generated in {elapsed:.2f}s")
    assert elapsed < 3.0, f"Too slow: {elapsed:.2f}s"


def test_enhanced_dataset_csv():
    """generate_enhanced_dataset produces valid CSV."""
    from spark_jobs.large_dataset_generator import generate_enhanced_dataset
    import tempfile
    tmp = tempfile.NamedTemporaryFile(suffix='.csv', delete=False, mode='w')
    tmp.close()
    try:
        out = generate_enhanced_dataset(count=100, output_file=tmp.name)
        assert os.path.exists(out), "CSV not generated"
        import pandas as pd
        df = pd.read_csv(out)
        assert len(df) == 100, f"Expected 100 rows, got {len(df)}"
        expected_cols = {"id", "title", "company", "location", "skills", "salary_min",
                         "salary_max", "work_mode", "job_type", "experience_level",
                         "description", "apply_url", "country", "source", "posted_date"}
        assert expected_cols.issubset(set(df.columns)), f"Missing columns: {expected_cols - set(df.columns)}"
    finally:
        os.unlink(tmp.name)


# ── Runner ──

if __name__ == '__main__':
    print("\n" + "=" * 60)
    print("  Task 1 — Data Loader Tests")
    print("=" * 60 + "\n")

    run_test("Synthetic fallback returns 5000 jobs", test_synthetic_fallback_returns_5000)
    run_test("All generated jobs have 15 columns", test_synthetic_jobs_have_all_columns)
    run_test("Work mode distribution is realistic", test_work_mode_distribution)
    run_test("Salary ranges are within bounds", test_salary_ranges_by_role)
    run_test("Experience level distribution is realistic", test_experience_level_distribution)
    run_test("Skills field is always a list", test_skills_are_lists)
    run_test("_parse_skills handles delimiters", test_parse_skills_handles_delimiters)
    run_test("_infer_work_mode detects work modes", test_infer_work_mode)
    run_test("_infer_experience parses title keywords", test_infer_experience)
    run_test("_extract_country extracts country codes", test_extract_country)
    run_test("5000 jobs generate in <3 seconds", test_synthetic_generator_speed)
    run_test("Enhanced dataset CSV generation", test_enhanced_dataset_csv)

    print(f"\n{'=' * 60}")
    print(f"  Results: {test_results['passed']}/{test_results['total']} passed")
    if test_results["failed"]:
        print(f"  FAILURES: {test_results['failed']}")
    print(f"{'=' * 60}\n")
