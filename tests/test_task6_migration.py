"""
Task 6 — Schema Migration Tests
=================================
Tests that the DB migration is idempotent and all 9 new columns are added.

Run: python -m pytest tests/test_task6_migration.py -v
Or:  python tests/test_task6_migration.py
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

def test_migration_is_idempotent():
    """Call migrate_db() twice — second call should be a no-op."""
    from sql.init_db import migrate_db
    migrate_db()  # first call: adds columns if missing
    migrate_db()  # second call: must not throw "duplicate column"
    # If we got here without exception, the migration is idempotent
    assert True


def test_all_9_columns_exist():
    """Verify all 9 extended columns are present in the jobs table."""
    from sql.init_db import DB_PATH
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute("PRAGMA table_info(jobs)")
    columns = {row[1] for row in cursor.fetchall()}
    conn.close()

    expected = {"source", "posted_date", "created_at", "work_mode",
                "job_type", "experience_level", "description",
                "apply_url", "country"}
    missing = expected - columns
    assert not missing, f"Missing columns: {missing}"


def test_init_db_does_not_crash():
    """init_db() can be called on an existing DB without errors."""
    from sql.init_db import init_db
    init_db()  # should succeed silently
    assert True


# ── Runner ──

if __name__ == '__main__':
    print("\n" + "=" * 60)
    print("  Task 6 — Schema Migration Tests")
    print("=" * 60 + "\n")

    run_test("Migration is idempotent (2x call)", test_migration_is_idempotent)
    run_test("All 9 columns exist in jobs table", test_all_9_columns_exist)
    run_test("init_db() does not crash on existing DB", test_init_db_does_not_crash)

    print(f"\n{'=' * 60}")
    print(f"  Results: {test_results['passed']}/{test_results['total']} passed")
    if test_results["failed"]:
        print(f"  FAILURES: {test_results['failed']}")
    print(f"{'=' * 60}\n")
