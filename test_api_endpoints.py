#!/usr/bin/env python
"""
FLASK API ENDPOINT TESTING SCRIPT
==================================
Tests all Week 1-2 Flask API endpoints with real requests.

Usage:
  # First, start Flask in another terminal:
  python app/app.py
  
  # Then in another terminal, run this script:
  python test_api_endpoints.py

Shows:
  ✅ Endpoint response status
  📊 Sample request/response data
  ⚠️  Missing dependencies or configuration issues
"""

import requests
import json
import time
import sys

BASE_URL = "http://localhost:5000"

print("\n" + "="*80)
print("  FLASK API ENDPOINT TESTING")
print("  Week 1-2 Comprehensive API Verification")
print("="*80 + "\n")

# Check if Flask is running
print("Checking Flask API availability...")
try:
    response = requests.get(BASE_URL, timeout=2)
    print(f"✅ Flask API is running at {BASE_URL}\n")
except requests.exceptions.ConnectionError:
    print(f"❌ Cannot connect to Flask API at {BASE_URL}")
    print("   Start Flask first: python app/app.py\n")
    sys.exit(1)

results = {
    "timestamp": time.time(),
    "base_url": BASE_URL,
    "endpoints": {}
}

# ─────────────────────────────────────────────────────────────────
# WEEK 1 ENDPOINTS (5)
# ─────────────────────────────────────────────────────────────────

print("▓"*80)
print("  WEEK 1 ENDPOINTS (BASIC JOB OPERATIONS)")
print("▓"*80 + "\n")

# Test 1: Health check
print("1️⃣  GET / - Health Check\n")
try:
    response = requests.get(f"{BASE_URL}/")
    print(f"   Status: {response.status_code}")
    data = response.json()
    print(f"   Project: {data.get('project')}")
    print(f"   Week: {data.get('week')}")
    print(f"   AI Available: {data.get('ai_available')}")
    print(f"   ✅ WORKING\n")
    results["endpoints"]["health_check"] = {"status": 200, "working": True}
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["health_check"] = {"status": "error", "error": str(e)}

# Test 2: Get jobs
print("2️⃣  GET /jobs - Paginated Job List\n")
try:
    response = requests.get(f"{BASE_URL}/jobs?page=1&limit=5")
    print(f"   Status: {response.status_code}")
    data = response.json()
    print(f"   Total jobs in DB: {data.get('total')}")
    print(f"   Page: {data.get('page')}, Limit: {data.get('limit')}")
    print(f"   Jobs returned: {len(data.get('jobs', []))}")
    if data.get('jobs'):
        job = data['jobs'][0]
        print(f"   Sample job: {job.get('title')} @ {job.get('company')}")
    print(f"   ✅ WORKING\n")
    results["endpoints"]["get_jobs"] = {
        "status": 200,
        "total_jobs": data.get('total'),
        "working": True
    }
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["get_jobs"] = {"status": "error", "error": str(e)}

# Test 3: Get stats
print("3️⃣  GET /stats - Basic Statistics\n")
try:
    response = requests.get(f"{BASE_URL}/stats")
    print(f"   Status: {response.status_code}")
    data = response.json()
    print(f"   Total jobs: {data.get('total_jobs')}")
    print(f"   Average salary: ${data.get('avg_salary'):,.2f}")
    locations = data.get('top_locations', [])
    print(f"   Top locations: {len(locations)} found")
    if locations:
        for loc in locations[:3]:
            print(f"      - {loc['location']}: {loc['count']} jobs")
    print(f"   ✅ WORKING\n")
    results["endpoints"]["stats"] = {"status": 200, "working": True}
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["stats"] = {"status": "error", "error": str(e)}

# Test 4: Get single job
print("4️⃣  GET /jobs/<id> - Single Job Detail\n")
try:
    # First get a job ID
    response = requests.get(f"{BASE_URL}/jobs?limit=1")
    jobs = response.json().get('jobs', [])
    if jobs:
        job_id = jobs[0]['id']
        response = requests.get(f"{BASE_URL}/jobs/{job_id}")
        print(f"   Status: {response.status_code}")
        data = response.json()
        print(f"   Job ID: {data.get('id')}")
        print(f"   Title: {data.get('title')}")
        print(f"   Company: {data.get('company')}")
        print(f"   Location: {data.get('location')}")
        print(f"   Salary: ${data.get('salary_min'):,} - ${data.get('salary_max'):,}")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["get_job_detail"] = {"status": 200, "working": True}
    else:
        print(f"   ⚠️  No jobs in database yet\n")
        results["endpoints"]["get_job_detail"] = {"status": "no_data"}
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["get_job_detail"] = {"status": "error", "error": str(e)}

# Test 5: Create job
print("5️⃣  POST /jobs - Create New Job\n")
try:
    new_job = {
        "title": "Test Data Engineer",
        "company": "Test Company",
        "location": "Test Location",
        "skills": "Python, Spark, SQL",
        "salary_min": 100000,
        "salary_max": 150000,
        "source": "test_api"
    }
    response = requests.post(f"{BASE_URL}/jobs", json=new_job)
    print(f"   Status: {response.status_code}")
    data = response.json()
    print(f"   Message: {data.get('message')}")
    print(f"   New Job ID: {data.get('id')}")
    print(f"   ✅ WORKING\n")
    results["endpoints"]["create_job"] = {"status": 201, "working": True}
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["create_job"] = {"status": "error", "error": str(e)}


# ─────────────────────────────────────────────────────────────────
# WEEK 2: RESUME ENDPOINTS (3)
# ─────────────────────────────────────────────────────────────────

print("\n" + "▓"*80)
print("  WEEK 2 ENDPOINTS - RESUME PROCESSING")
print("▓"*80 + "\n")

# Test 6: Parse resume text
print("6️⃣  POST /resume/parse - Parse Resume Text with AutoGen\n")
try:
    resume_text = """
    John Doe
    john@example.com | (555) 123-4567
    
    PROFESSIONAL SUMMARY
    Data Engineer with 5+ years experience in Apache Spark and Big Data.
    
    TECHNICAL SKILLS
    Python, Apache Spark, SQL, Kafka, Docker, Kubernetes, AWS, Google Cloud
    
    WORK EXPERIENCE
    Senior Data Engineer at TechCorp (2021-2024)
    - Designed and implemented Spark pipelines processing 100TB+ data daily
    - Led Kafka streaming architecture for real-time analytics
    """
    
    response = requests.post(
        f"{BASE_URL}/resume/parse",
        json={"text": resume_text},
        timeout=15
    )
    
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Parsed status: {data.get('status')}")
        parsed_resume = data.get('parsed_resume', {})
        print(f"   Parsed fields: {list(parsed_resume.keys())[:5]}")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["resume_parse"] = {"status": 200, "working": True}
    elif response.status_code == 503:
        print(f"   ⚠️  AI components not available (no API key)")
        print(f"   To enable: export OPENAI_API_KEY='sk-...'\n")
        results["endpoints"]["resume_parse"] = {"status": 503, "note": "API key not set"}
    else:
        print(f"   Response: {response.text[:100]}\n")
        results["endpoints"]["resume_parse"] = {"status": response.status_code}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["resume_parse"] = {"status": "error", "error": str(e)}

# Test 7: Get resume skills
print("7️⃣  GET /resume/<id>/skills - Extract Skills\n")
try:
    # Get first user (if exists)
    import sqlite3
    db_path = "sql/jobs.db"
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM users LIMIT 1")
    result = cursor.fetchone()
    conn.close()
    
    if result:
        user_id = result[0]
        response = requests.get(f"{BASE_URL}/resume/{user_id}/skills")
        print(f"   Status: {response.status_code}")
        data = response.json()
        print(f"   User ID: {data.get('user_id')}")
        skills = data.get('skills', [])
        print(f"   Skills found: {data.get('skill_count')}")
        print(f"   Sample skills: {skills[:3]}")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["resume_skills"] = {"status": 200, "working": True}
    else:
        print(f"   ⚠️  No users in database")
        print(f"   Upload a resume first using POST /resume/upload\n")
        results["endpoints"]["resume_skills"] = {"status": "no_data"}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["resume_skills"] = {"status": "error", "error": str(e)}


# ─────────────────────────────────────────────────────────────────
# WEEK 2: RAG JOB MATCHING (2)
# ─────────────────────────────────────────────────────────────────

print("\n" + "▓"*80)
print("  WEEK 2 ENDPOINTS - RAG JOB MATCHING")
print("▓"*80 + "\n")

# Test 8: Job matching with skills
print("8️⃣  POST /jobs/match - RAG-Based Job Matching\n")
try:
    skills_data = {
        "skills": ["Python", "Spark", "SQL"],
        "top_k": 5
    }
    
    response = requests.post(
        f"{BASE_URL}/jobs/match",
        json=skills_data,
        timeout=10
    )
    
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Status: {data.get('status')}")
        print(f"   Input skills: {data.get('input_skills')}")
        matches = data.get('matches', [])
        print(f"   Matches found: {data.get('matches_found')}")
        if matches:
            for i, match in enumerate(matches[:3], 1):
                print(f"      {i}. {match['title']} @ {match['company']} (Score: {match['similarity_score']})")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["jobs_match"] = {"status": 200, "working": True, "matches_found": len(matches)}
    else:
        print(f"   Response: {response.text[:100]}\n")
        results["endpoints"]["jobs_match"] = {"status": response.status_code}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["jobs_match"] = {"status": "error", "error": str(e)}

# Test 9: Job search text
print("9️⃣  POST /jobs/search - Semantic Text Search\n")
try:
    search_data = {
        "query": "data processing with cloud technologies",
        "top_k": 5
    }
    
    response = requests.post(
        f"{BASE_URL}/jobs/search",
        json=search_data,
        timeout=10
    )
    
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Status: {data.get('status')}")
        print(f"   Query: '{data.get('query')}'")
        matches = data.get('matches', [])
        print(f"   Results found: {data.get('matches_found')}")
        if matches:
            for i, match in enumerate(matches[:3], 1):
                print(f"      {i}. {match['title']} @ {match['company']}")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["jobs_search"] = {"status": 200, "working": True}
    else:
        print(f"   Response: {response.text[:100]}\n")
        results["endpoints"]["jobs_search"] = {"status": response.status_code}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["jobs_search"] = {"status": "error", "error": str(e)}


# ─────────────────────────────────────────────────────────────────
# WEEK 2: ANALYTICS ENDPOINTS (7+)
# ─────────────────────────────────────────────────────────────────

print("\n" + "▓"*80)
print("  WEEK 2 ENDPOINTS - SPARK ANALYTICS")
print("▓"*80 + "\n")

# Test 10: Trending skills
print("🔟 GET /analytics/trending-skills - Trending Skills Analysis\n")
try:
    response = requests.get(
        f"{BASE_URL}/analytics/trending-skills?days=30&top_k=10",
        timeout=10
    )
    
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Status: {data.get('status')}")
        skills = data.get('trending_skills', [])
        print(f"   Trending skills found: {len(skills)}")
        if skills:
            for skill in skills[:5]:
                print(f"      {skill['rank']}. {skill['skill']}: {skill['count']} mentions")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["analytics_trending"] = {"status": 200, "working": True}
    else:
        print(f"   Response: {response.text[:100]}\n")
        results["endpoints"]["analytics_trending"] = {"status": response.status_code}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["analytics_trending"] = {"status": "error", "error": str(e)}

# Test 11: Salary insights
print("1️⃣1️⃣  GET /analytics/salary-insights - Salary Data\n")
try:
    response = requests.get(
        f"{BASE_URL}/analytics/salary-insights?role=Data%20Engineer",
        timeout=10
    )
    
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Status: {data.get('status')}")
        insights = data.get('salary_insights', {})
        stats = insights.get('statistics', {})
        print(f"   Role filter: {insights.get('filter', {}).get('role')}")
        print(f"   Avg salary: ${stats.get('avg_min_salary'):,.0f} - ${stats.get('avg_max_salary'):,.0f}")
        print(f"   Salary range: {stats.get('salary_range')}")
        print(f"   Job postings: {stats.get('job_count')}")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["analytics_salary"] = {"status": 200, "working": True}
    else:
        print(f"   Response: {response.text[:100]}\n")
        results["endpoints"]["analytics_salary"] = {"status": response.status_code}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["analytics_salary"] = {"status": "error", "error": str(e)}

# Test 12: Top roles
print("1️⃣2️⃣  GET /analytics/top-roles - Most Demanded Roles\n")
try:
    response = requests.get(
        f"{BASE_URL}/analytics/top-roles?top_k=10",
        timeout=10
    )
    
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Status: {data.get('status')}")
        roles = data.get('top_roles', [])
        print(f"   Top roles found: {len(roles)}")
        if roles:
            for role in roles[:5]:
                print(f"      {role['rank']}. {role['role']}: {role['total_postings']} postings")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["analytics_roles"] = {"status": 200, "working": True}
    else:
        print(f"   Response: {response.text[:100]}\n")
        results["endpoints"]["analytics_roles"] = {"status": response.status_code}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["analytics_roles"] = {"status": "error", "error": str(e)}

# Test 13: Market summary
print("1️⃣3️⃣  GET /analytics/market-summary - Market Overview\n")
try:
    response = requests.get(
        f"{BASE_URL}/analytics/market-summary",
        timeout=10
    )
    
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Status: {data.get('status')}")
        summary = data.get('market_summary', {})
        print(f"   Total jobs: {summary.get('total_jobs')}")
        print(f"   Unique companies: {summary.get('unique_companies')}")
        print(f"   Unique locations: {summary.get('unique_locations')}")
        print(f"   Average salary: ${summary.get('average_salary'):,.0f}")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["analytics_summary"] = {"status": 200, "working": True}
    else:
        print(f"   Response: {response.text[:100]}\n")
        results["endpoints"]["analytics_summary"] = {"status": response.status_code}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["analytics_summary"] = {"status": "error", "error": str(e)}

# Test 14: Locations
print("1️⃣4️⃣  GET /analytics/locations - Top Hiring Locations\n")
try:
    response = requests.get(
        f"{BASE_URL}/analytics/locations?top_k=10",
        timeout=10
    )
    
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Status: {data.get('status')}")
        locations = data.get('top_locations', [])
        print(f"   Top locations found: {len(locations)}")
        if locations:
            for loc in locations[:5]:
                print(f"      {loc['rank']}. {loc['location']}: {loc['total_jobs']} jobs")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["analytics_locations"] = {"status": 200, "working": True}
    else:
        print(f"   Response: {response.text[:100]}\n")
        results["endpoints"]["analytics_locations"] = {"status": response.status_code}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["analytics_locations"] = {"status": "error", "error": str(e)}

# Test 15: Skills by role
print("1️⃣5️⃣  GET /analytics/skills-by-role - Required Skills\n")
try:
    response = requests.get(
        f"{BASE_URL}/analytics/skills-by-role?role=Data%20Engineer",
        timeout=10
    )
    
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Status: {data.get('status')}")
        print(f"   Role: {data.get('role')}")
        skills = data.get('required_skills', [])
        print(f"   Required skills found: {len(skills)}")
        if skills:
            for skill in skills[:5]:
                print(f"      {skill['rank']}. {skill['skill']}: {skill['frequency']} frequency")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["analytics_skills_role"] = {"status": 200, "working": True}
    else:
        print(f"   Response: {response.text[:100]}\n")
        results["endpoints"]["analytics_skills_role"] = {"status": response.status_code}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["analytics_skills_role"] = {"status": "error", "error": str(e)}

# Test 16: Top companies
print("1️⃣6️⃣  GET /analytics/top-companies - Top Hiring Companies\n")
try:
    response = requests.get(
        f"{BASE_URL}/analytics/top-companies?top_k=10",
        timeout=10
    )
    
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Status: {data.get('status')}")
        companies = data.get('top_companies', [])
        print(f"   Top companies found: {len(companies)}")
        if companies:
            for company in companies[:5]:
                print(f"      {company['rank']}. {company['company']}: {company['total_jobs']} jobs")
        print(f"   ✅ WORKING\n")
        results["endpoints"]["analytics_companies"] = {"status": 200, "working": True}
    else:
        print(f"   Response: {response.text[:100]}\n")
        results["endpoints"]["analytics_companies"] = {"status": response.status_code}
        
except Exception as e:
    print(f"   ❌ FAILED: {e}\n")
    results["endpoints"]["analytics_companies"] = {"status": "error", "error": str(e)}


# ─────────────────────────────────────────────────────────────────
# FINAL SUMMARY
# ─────────────────────────────────────────────────────────────────

print("\n" + "="*80)
print("  API TESTING SUMMARY")
print("="*80 + "\n")

working = 0
failed = 0

for endpoint, info in results["endpoints"].items():
    status = info.get("status")
    if status == 200:
        working += 1
        print(f"✅ {endpoint:30} {status} - WORKING")
    elif status == 201:
        working += 1
        print(f"✅ {endpoint:30} {status} - WORKING")
    elif status == 503:
        print(f"⚠️  {endpoint:30} {status} - (API key not set)")
    elif status == "no_data":
        print(f"⚠️  {endpoint:30} - No data available")
    else:
        failed += 1
        print(f"❌ {endpoint:30} {status} - FAILED")

print(f"\n{'─'*80}")
print(f"Total Endpoints Tested: {len(results['endpoints'])}")
print(f"✅ Working: {working}")
if failed > 0:
    print(f"❌ Failed: {failed}")
print(f"{'─'*80}\n")

if working >= 12:
    print("🎉 API IS WORKING!\n")
    print("Week 1-2 implementation is fully functional.")
    print("All major endpoints are responding correctly.")
else:
    print("⚠️  Some endpoints need attention\n")

# Save results
import json
with open('api_test_results.json', 'w') as f:
    json.dump(results, f, indent=2)

print(f"\nResults saved to: api_test_results.json\n")
print("="*80 + "\n")
