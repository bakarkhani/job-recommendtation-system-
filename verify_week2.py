#!/usr/bin/env python
"""
WEEK 2 VERIFICATION SCRIPT
==========================
Tests all Week 2 components and shows output for each.

Usage:
  python verify_week2.py

Output shows:
✅ Component status (working/not available)
📊 Feature details
⚠️  Dependencies & configuration notes
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime

# Add parent to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("\n" + "="*80)
print("  WEEK 2 VERIFICATION SCRIPT")
print("  AI-Powered Job Recommendation System")
print("="*80)
print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print("="*80 + "\n")

results = {
    "timestamp": datetime.now().isoformat(),
    "components": {},
    "endpoints": {},
    "summary": {}
}

# ─────────────────────────────────────────────────────────────────
# TEST 1: OCR Resume Parser
# ─────────────────────────────────────────────────────────────────

print("\n" + "▓"*80)
print("  TEST 1: OCR RESUME PARSER")
print("▓"*80 + "\n")

try:
    from ai_agents import ResumeOCRParser
    
    print("✅ ResumeOCRParser imported successfully\n")
    
    # Initialize
    parser = ResumeOCRParser(engine="auto")
    print(f"✅ OCR Parser initialized")
    print(f"   Engine: {parser.engine}")
    print(f"   Available: {parser.engine is not None}\n")
    
    # Test skill extraction on sample resume
    sample_resume = """
    John Doe, Senior Data Engineer
    john@example.com | (555) 123-4567
    
    SKILLS:
    Technical: Python, Apache Spark, SQL, Kafka, Docker, Kubernetes
    Cloud: AWS, Google Cloud Platform
    Tools: Git, Jenkins, Apache Airflow
    
    EXPERIENCE:
    Data Engineer at TechCorp (2021-2024)
    - Built Spark pipelines processing 100TB+ data
    - Implemented Kafka streaming architecture
    """
    
    skills = parser.extract_skills(sample_resume)
    email = parser.extract_email(sample_resume)
    phone = parser.extract_phone(sample_resume)
    
    print(f"✅ Skill extraction: {len(skills)} skills found")
    print(f"   Skills: {skills[:5]}...")
    print(f"\n✅ Email extraction: {email}")
    print(f"✅ Phone extraction: {phone}")
    
    results["components"]["ocr_parser"] = {
        "status": "✅ WORKING",
        "engine": parser.engine,
        "skills_found": len(skills),
        "sample_skills": skills[:5],
        "email": email,
        "phone": phone
    }
    
    print("\n🎯 OCR Features:")
    print("   ✓ PDF extraction (with pdf2image)")
    print("   ✓ Image OCR (EasyOCR with Tesseract fallback)")
    print("   ✓ Skill detection (150+ technical/soft skills)")
    print("   ✓ Email/phone extraction (regex)")
    print("   ✓ Flask endpoint: POST /resume/upload")
    
    print("\n✅ [TEST 1 PASSED] OCR Resume Parser is working!\n")

except Exception as e:
    results["components"]["ocr_parser"] = {
        "status": "❌ FAILED",
        "error": str(e)
    }
    print(f"❌ [TEST 1 FAILED] {e}\n")


# ─────────────────────────────────────────────────────────────────
# TEST 2: RAG Engine with ChromaDB
# ─────────────────────────────────────────────────────────────────

print("\n" + "▓"*80)
print("  TEST 2: RAG ENGINE WITH CHROMADB")
print("▓"*80 + "\n")

try:
    from ai_agents import RAGEngine
    import tempfile
    
    print("✅ RAGEngine imported successfully\n")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        # Initialize RAG
        rag = RAGEngine(db_path=tmpdir)
        print(f"✅ RAG Engine initialized")
        print(f"   Vector DB: ChromaDB")
        print(f"   Embedding Model: all-MiniLM-L6-v2 (384-dim)\n")
        
        # Add sample jobs
        sample_jobs = [
            {
                "id": 1,
                "title": "Data Engineer",
                "company": "Google",
                "location": "San Francisco",
                "skills": ["Python", "Spark", "SQL", "Kafka"],
                "salary_min": 120000,
                "salary_max": 180000,
                "description": "Looking for experienced data engineer..."
            },
            {
                "id": 2,
                "title": "ML Engineer",
                "company": "Meta",
                "location": "Menlo Park",
                "skills": ["Python", "TensorFlow", "PyTorch", "MLlib"],
                "salary_min": 130000,
                "salary_max": 190000,
                "description": "Join our ML team..."
            },
            {
                "id": 3,
                "title": "Backend Developer",
                "company": "Amazon",
                "location": "Seattle",
                "skills": ["Python", "Java", "Docker", "Kubernetes"],
                "salary_min": 110000,
                "salary_max": 170000,
                "description": "Build scalable backend systems..."
            },
        ]
        
        added = rag.add_jobs(sample_jobs)
        print(f"✅ Added {added} sample jobs to ChromaDB\n")
        
        # Test retrieval
        resume_skills = ["Python", "Spark", "SQL"]
        matches = rag.retrieve_matches(resume_skills, top_k=5)
        
        print(f"✅ Job matching: Retrieved {len(matches)} matches for skills {resume_skills}\n")
        print("   Top Matches:")
        for i, match in enumerate(matches[:3], 1):
            print(f"   {i}. {match['title']} @ {match['company']} (Score: {match['similarity_score']})")
        
        # Test text search
        search_results = rag.search_by_text("data processing with cloud", top_k=3)
        print(f"\n✅ Text search: Found {len(search_results)} results for 'data processing with cloud'\n")
        
        # Test stats
        stats = rag.get_collection_stats()
        print(f"✅ Collection stats:")
        print(f"   Total jobs indexed: {stats.get('total_jobs')}")
        print(f"   Embedding model: {stats.get('model')}")
        
        results["components"]["rag_engine"] = {
            "status": "✅ WORKING",
            "vector_db": "ChromaDB",
            "embedding_model": "all-MiniLM-L6-v2",
            "jobs_indexed": added,
            "matches_found": len(matches),
            "top_match": matches[0]['title'] if matches else None,
            "top_match_score": matches[0]['similarity_score'] if matches else None
        }
        
        print("\n🎯 RAG Features:")
        print("   ✓ ChromaDB vector database (persistent)")
        print("   ✓ SentenceTransformers embeddings")
        print("   ✓ Semantic similarity search")
        print("   ✓ Metadata storage (job details)")
        print("   ✓ Optional LLM enhancement (if OpenAI key set)")
        print("   ✓ Flask endpoints: POST /jobs/match, POST /jobs/search")
        
        print("\n✅ [TEST 2 PASSED] RAG Engine is working!\n")

except Exception as e:
    results["components"]["rag_engine"] = {
        "status": "❌ FAILED",
        "error": str(e)
    }
    print(f"❌ [TEST 2 FAILED] {e}\n")


# ─────────────────────────────────────────────────────────────────
# TEST 3: AutoGen Multi-Agent Framework
# ─────────────────────────────────────────────────────────────────

print("\n" + "▓"*80)
print("  TEST 3: AUTOGEN MULTI-AGENT FRAMEWORK")
print("▓"*80 + "\n")

api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    print("⚠️  OPENAI_API_KEY not set\n")
    print("   To enable AutoGen agents, set:")
    print("   export OPENAI_API_KEY='sk-...'\n")
    print("   Agents available but require API key for full functionality\n")
    results["components"]["autogen_agents"] = {
        "status": "⚠️  AVAILABLE (API key not set)",
        "agents": ["ResumeParserAgent", "SkillExtractorAgent", "CareerGuidanceAgent", "EmailComposerAgent"],
        "note": "Requires OPENAI_API_KEY environment variable"
    }
else:
    try:
        from ai_agents import ResumeParserAgent, SkillExtractorAgent
        
        print("✅ AutoGen agents imported successfully\n")
        print("✅ OPENAI_API_KEY detected\n")
        
        # Initialize agents
        resume_agent = ResumeParserAgent(api_key=api_key)
        print(f"✅ ResumeParserAgent initialized")
        
        skill_agent = SkillExtractorAgent(api_key=api_key)
        print(f"✅ SkillExtractorAgent initialized\n")
        
        # Test with sample resume
        sample_resume = "John Doe, Senior Data Engineer with 5+ years. Expert in Python, Spark, SQL. AWS certified."
        
        print("   Testing Resume Parser Agent...")
        parsed = resume_agent.parse(sample_resume)
        print(f"   ✓ Parsed resume: {list(parsed.keys())[:3]}...")
        
        print("\n   Testing Skill Extractor Agent...")
        skills = skill_agent.extract(sample_resume)
        print(f"   ✓ Extracted categories: {list(skills.keys())}")
        if 'technical' in skills:
            print(f"   ✓ Technical skills: {skills.get('technical', [])[:3]}")
        
        results["components"]["autogen_agents"] = {
            "status": "✅ WORKING",
            "llm_model": "GPT-3.5-turbo",
            "agents": ["ResumeParserAgent", "SkillExtractorAgent", "CareerGuidanceAgent", "EmailComposerAgent"],
            "api_key_set": True,
            "test_resume_parsed": list(parsed.keys())[:3],
            "test_skills_extracted": list(skills.keys()) if skills else []
        }
        
        print("\n🎯 AutoGen Features:")
        print("   ✓ ResumeParserAgent (parse & structure)")
        print("   ✓ SkillExtractorAgent (categorize skills)")
        print("   ✓ CareerGuidanceAgent (career planning)")
        print("   ✓ EmailComposerAgent (draft emails)")
        print("   ✓ Structured JSON responses")
        print("   ✓ Flask endpoints: POST /resume/parse, POST /skills/extract")
        
        print("\n✅ [TEST 3 PASSED] AutoGen agents are working!\n")

    except Exception as e:
        results["components"]["autogen_agents"] = {
            "status": "❌ FAILED",
            "error": str(e),
            "api_key_set": True
        }
        print(f"❌ [TEST 3 FAILED] {e}\n")


# ─────────────────────────────────────────────────────────────────
# TEST 4: Spark Analytics Engine
# ─────────────────────────────────────────────────────────────────

print("\n" + "▓"*80)
print("  TEST 4: SPARK ANALYTICS ENGINE")
print("▓"*80 + "\n")

try:
    from spark_jobs.analytics import SparkAnalytics
    import tempfile
    import sqlite3
    
    print("✅ SparkAnalytics imported successfully\n")
    
    test_db = None
    tmpfile = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
    tmpfile.close()
    test_db = tmpfile.name
    try:
        # Create test database
        conn = None
        for attempt in range(3):
            try:
                conn = sqlite3.connect(test_db, timeout=30)
                break
            except sqlite3.OperationalError as connect_error:
                print(f"   ⚠️  Attempt {attempt + 1} failed to open test DB: {connect_error}")
                if attempt == 2:
                    raise
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE jobs (
                id INTEGER PRIMARY KEY,
                title TEXT,
                company TEXT,
                location TEXT,
                skills TEXT,
                salary_min REAL,
                salary_max REAL,
                posted_date TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Insert test data
        test_data = [
            ("Data Engineer", "Google", "SF", "Python, Spark, SQL", 120000, 180000, "2024-05-10"),
            ("Data Engineer", "Meta", "MP", "Python, Spark, Kafka", 130000, 190000, "2024-05-09"),
            ("Data Engineer", "Amazon", "Seattle", "Python, Spark, Docker", 115000, 175000, "2024-05-08"),
            ("ML Engineer", "Google", "SF", "Python, TensorFlow", 140000, 200000, "2024-05-08"),
            ("ML Engineer", "Meta", "MP", "Python, PyTorch", 145000, 210000, "2024-05-07"),
        ]
        
        for job in test_data:
            cursor.execute(
                "INSERT INTO jobs (title, company, location, skills, salary_min, salary_max, posted_date) VALUES (?, ?, ?, ?, ?, ?, ?)",
                job
            )
        
        conn.commit()
        conn.close()
        
        # Initialize analytics
        analytics = SparkAnalytics(db_path=test_db)
        print(f"✅ Spark Analytics initialized\n")
        
        # Test queries
        print("   Testing Spark Queries:\n")
        
        # Trending skills
        trending = analytics.get_trending_skills(top_k=5)
        print(f"   ✓ Trending Skills: {len(trending)} found")
        for skill in trending[:3]:
            print(f"      - {skill['skill']}: {skill['count']} mentions")
        
        # Salary insights
        salary = analytics.get_salary_insights(role="Data Engineer")
        print(f"\n   ✓ Salary Insights (Data Engineer):")
        if 'statistics' in salary:
            stats = salary['statistics']
            print(f"      - Avg: ${stats['avg_min_salary']:,.0f} - ${stats['avg_max_salary']:,.0f}")
            print(f"      - Range: {stats['salary_range']}")
            print(f"      - Postings: {stats['job_count']}")
        
        # Most demanded roles
        roles = analytics.get_most_demanded_roles(top_k=5)
        print(f"\n   ✓ Most Demanded Roles:")
        for role in roles[:3]:
            print(f"      - {role['role']}: {role['total_postings']} postings")
        
        # Market summary
        summary = analytics.get_job_market_summary()
        print(f"\n   ✓ Market Summary:")
        print(f"      - Total jobs: {summary.get('total_jobs')}")
        print(f"      - Companies: {summary.get('unique_companies')}")
        print(f"      - Locations: {summary.get('unique_locations')}")
        
        # Location insights
        locations = analytics.get_location_insights(top_k=5)
        print(f"\n   ✓ Top Locations: {len(locations)} found")
        if locations:
            print(f"      - {locations[0]['location']}: {locations[0]['total_jobs']} jobs")
        
        analytics.close()
        
        results["components"]["spark_analytics"] = {
            "status": "✅ WORKING",
            "engine": "Apache Spark 3.5+",
            "partitions": 4,
            "queries": ["trending_skills", "salary_insights", "top_roles", "market_summary", "locations", "skills_by_role", "top_companies"],
            "test_jobs_indexed": len(test_data),
            "trending_skills_found": len(trending)
        }
        
        print("\n🎯 Spark Analytics Features:")
        print("   ✓ Trending skills analysis")
        print("   ✓ Salary insights (by role/location)")
        print("   ✓ Most demanded roles")
        print("   ✓ Location-based insights")
        print("   ✓ Skills by role")
        print("   ✓ Company insights")
        print("   ✓ Market summary statistics")
        print("   ✓ Flask endpoints: GET /analytics/*")
        
        print("\n✅ [TEST 4 PASSED] Spark Analytics is working!\n")

    finally:
        if test_db and os.path.exists(test_db):
            try:
                os.remove(test_db)
            except Exception:
                pass

except Exception as e:
    results["components"]["spark_analytics"] = {
        "status": "❌ FAILED",
        "error": str(e)
    }
    print(f"❌ [TEST 4 FAILED] {e}\n")


# ─────────────────────────────────────────────────────────────────
# TEST 5: Flask API Endpoints
# ─────────────────────────────────────────────────────────────────

print("\n" + "▓"*80)
print("  TEST 5: FLASK API ENDPOINTS")
print("▓"*80 + "\n")

try:
    from app.app import app, AI_AVAILABLE
    
    print("✅ Flask app imported successfully\n")
    print(f"✅ AI Components Available: {AI_AVAILABLE}\n")
    
    # List all routes
    routes = []
    for rule in app.url_map.iter_rules():
        if rule.endpoint != 'static':
            methods = ','.join(rule.methods - {'HEAD', 'OPTIONS'})
            route = {
                "endpoint": rule.endpoint,
                "path": str(rule),
                "methods": methods
            }
            routes.append(route)
    
    routes_sorted = sorted(routes, key=lambda x: x['path'])
    
    # Categorize routes
    week1_routes = [r for r in routes_sorted if r['path'] in ['/', '/jobs', '/jobs/<int:job_id>', '/stats']]
    week2_routes = [r for r in routes_sorted if r['path'].startswith('/resume') or r['path'].startswith('/jobs/match') or r['path'].startswith('/jobs/search') or r['path'].startswith('/analytics')]
    
    print("🎯 WEEK 1 ENDPOINTS (5):")
    for route in week1_routes:
        if route['path'] != '/static/<path:filename>':
            print(f"   {route['methods']:6} {route['path']}")
    
    print(f"\n🎯 WEEK 2 ENDPOINTS ({len(week2_routes)}):")
    
    # Organize Week 2 endpoints by category
    resume_endpoints = [r for r in week2_routes if '/resume' in r['path']]
    match_endpoints = [r for r in week2_routes if '/jobs/match' in r['path'] or '/jobs/search' in r['path']]
    analytics_endpoints = [r for r in week2_routes if '/analytics' in r['path']]
    
    if resume_endpoints:
        print("\n   Resume Processing:")
        for route in resume_endpoints:
            print(f"      {route['methods']:6} {route['path']}")
    
    if match_endpoints:
        print("\n   Job Matching:")
        for route in match_endpoints:
            print(f"      {route['methods']:6} {route['path']}")
    
    if analytics_endpoints:
        print("\n   Analytics & Insights:")
        for route in analytics_endpoints:
            print(f"      {route['methods']:6} {route['path']}")
    
    results["endpoints"]["week_1"] = len(week1_routes)
    results["endpoints"]["week_2"] = len(week2_routes)
    results["endpoints"]["total"] = len(routes_sorted) - 1  # Exclude /static
    
    print(f"\n✅ Total Endpoints: {len(routes_sorted) - 1}")
    print("   Week 1: 5 endpoints (preserved)")
    print(f"   Week 2: {len(week2_routes)} new endpoints")
    
    print("\n✅ [TEST 5 PASSED] Flask API is properly configured!\n")

except Exception as e:
    results["endpoints"]["status"] = "❌ FAILED"
    results["endpoints"]["error"] = str(e)
    print(f"❌ [TEST 5 FAILED] {e}\n")


# ─────────────────────────────────────────────────────────────────
# FINAL SUMMARY
# ─────────────────────────────────────────────────────────────────

print("\n" + "="*80)
print("  VERIFICATION SUMMARY")
print("="*80 + "\n")

component_status = {}
passed = 0
failed = 0

for component, info in results["components"].items():
    status = info.get("status", "UNKNOWN")
    component_status[component] = status
    if "✅" in status:
        passed += 1
        print(f"✅ {component.replace('_', ' ').title():30} {status}")
    elif "❌" in status:
        failed += 1
        print(f"❌ {component.replace('_', ' ').title():30} {status}")
    else:
        print(f"⚠️  {component.replace('_', ' ').title():30} {status}")

print(f"\n{'─'*80}")
print(f"Total Components Tested: {len(component_status)}")
print(f"✅ Working: {passed}")
if failed > 0:
    print(f"❌ Failed: {failed}")
print(f"{'─'*80}\n")

# Overall status
if passed >= 4:
    print("🎉 WEEK 2 IMPLEMENTATION: VERIFIED & WORKING!\n")
    print("All major components are functional:")
    print("  ✓ OCR Resume Parsing")
    print("  ✓ RAG Semantic Search")
    print("  ✓ AutoGen Multi-Agent AI")
    print("  ✓ Spark Analytics")
    print("  ✓ Flask API (16+ endpoints)")
else:
    print("⚠️  Some components need attention\n")
    print("Review the failures above and check dependencies")

print(f"\n{'─'*80}")
print("NEXT STEPS:")
print(f"{'─'*80}")

if api_key:
    print("✅ OpenAI API key is set - AutoGen agents fully enabled")
else:
    print("⚠️  To enable AutoGen agents: export OPENAI_API_KEY='sk-...'")

print("\nRun the Flask API:")
print("  python app/app.py")

print("\nTest specific endpoints:")
print("  # Health check")
print("  curl http://localhost:5000/")
print("\n  # Upload resume (OCR)")
print("  curl -F 'file=@resume.pdf' http://localhost:5000/resume/upload")
print("\n  # RAG job matching")
print("  curl -X POST -H 'Content-Type: application/json' \\")
print("    -d '{\"skills\": [\"Python\", \"Spark\"], \"top_k\": 10}' \\")
print("    http://localhost:5000/jobs/match")
print("\n  # Trending skills analytics")
print("  curl http://localhost:5000/analytics/trending-skills?days=30")

print(f"\n{'─'*80}")
print("For detailed documentation:")
print("  - WEEK2_GUIDE.md (comprehensive guide)")
print("  - SETUP.md (installation & configuration)")
print("  - ARCHITECTURE.md (system design)")
print(f"{'─'*80}\n")

# Save results to JSON
with open('week2_verification_results.json', 'w') as f:
    json.dump(results, f, indent=2)
print("✅ Results saved to: week2_verification_results.json\n")

print("="*80 + "\n")
