"""
Week 1-2 Flask Application Entry Point
AI-Powered Real-Time Job Recommendation System

Week 1 Features:
- Basic job CRUD operations
- Kafka producer/consumer integration

Week 2 Features:
- Resume upload & OCR parsing
- Skill extraction with AutoGen
- RAG-powered job matching
- Spark analytics & insights
"""

from flask import Flask, jsonify, request, send_file, render_template_string, redirect, url_for
import sqlite3
import os
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from functools import wraps

# Load environment variables from .env
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    print("[WARNING] python-dotenv not installed. Env vars from system only.")

# Week 2 imports
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

try:
    from ai_agents import ResumeOCRParser, ResumeExtractionError, RAGEngine, ResumeParserAgent, SkillExtractorAgent, CareerGuidanceAgent
    from spark_jobs.analytics import SparkAnalytics
    AI_AVAILABLE = True
except ImportError as e:
    AI_AVAILABLE = False
    print(f"[WARNING] AI agents not available: {e}")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# ── Startup: auto-migrate DB schema ──
try:
    from sql.init_db import init_db
    init_db()  # creates jobs.db and runs migrate_db() (idempotent)
    logger.info("[Flask] DB schema ready (migrated if needed)")
except Exception as e:
    logger.error(f"[Flask] DB init failed: {e}")

# Enable CORS manually
@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"]  = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS, PUT, DELETE"
    return response

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'sql', 'jobs.db')
DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
UPLOAD_DIR = os.path.join(DATA_DIR, 'uploads')
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Initialize AI components (lazy)
_ocr_parser = None
_rag_engine = None
_resume_parser_agent = None
_skill_extractor_agent = None
_career_guidance_agent = None
_spark_analytics = None


def get_ocr_parser():
    """Lazy initialize OCR parser."""
    global _ocr_parser
    if _ocr_parser is None and AI_AVAILABLE:
        try:
            gpu_enabled = os.getenv("OCR_GPU", "False").lower() == "true"
            _ocr_parser = ResumeOCRParser(gpu=gpu_enabled)
        except Exception as e:
            logger.error(f"[Flask] OCR parser init failed: {e}")
    return _ocr_parser


def get_rag_engine():
    """Lazy initialize RAG engine."""
    global _rag_engine
    if _rag_engine is None and AI_AVAILABLE:
        try:
            chroma_path = os.path.join(DATA_DIR, 'chroma_db')
            os.makedirs(chroma_path, exist_ok=True)
            # Force TF-IDF fallback for speed & offline use
            os.environ.setdefault("RAG_USE_SBERT", "0")
            _rag_engine = RAGEngine(db_path=chroma_path)
        except Exception as e:
            logger.error(f"[Flask] RAG engine init failed: {e}")
    return _rag_engine


def _seed_rag_if_empty(rag=None):
    """Auto-populate ChromaDB RAG engine from SQLite database if empty."""
    if not rag:
        rag = get_rag_engine()
    if not rag:
        return
    try:
        stats = rag.get_collection_stats()
        if stats.get('total_jobs', 0) == 0:
            logger.info("[Flask] RAG index is empty. Seeding from SQLite jobs database...")
            conn = get_db()
            rows = conn.execute("SELECT * FROM jobs LIMIT 1000").fetchall()
            conn.close()
            
            jobs = [dict(row) for row in rows]
            for job in jobs:
                if isinstance(job.get('skills'), str):
                    job['skills'] = [s.strip() for s in job['skills'].split(",") if s.strip()]
                elif not job.get('skills'):
                    job['skills'] = []
            
            if jobs:
                rag.add_jobs(jobs)
                logger.info(f"[Flask] RAG successfully seeded with {len(jobs)} jobs.")
            else:
                logger.warning("[Flask] No jobs in SQLite to seed RAG.")
    except Exception as e:
        logger.error(f"[Flask] _seed_rag_if_empty failed: {e}")


def get_resume_parser_agent():
    """Lazy initialize Resume Parser Agent."""
    global _resume_parser_agent
    if _resume_parser_agent is None and AI_AVAILABLE:
        try:
            api_key = os.getenv("OPENAI_API_KEY")
            if api_key:
                _resume_parser_agent = ResumeParserAgent(api_key=api_key)
            else:
                logger.warning("[Flask] OPENAI_API_KEY not set, AutoGen agents unavailable")
        except Exception as e:
            logger.error(f"[Flask] Resume parser agent init failed: {e}")
    return _resume_parser_agent


def get_skill_extractor_agent():
    """Lazy initialize Skill Extractor Agent."""
    global _skill_extractor_agent
    if _skill_extractor_agent is None and AI_AVAILABLE:
        try:
            api_key = os.getenv("OPENAI_API_KEY")
            if api_key:
                _skill_extractor_agent = SkillExtractorAgent(api_key=api_key)
            else:
                logger.warning("[Flask] OPENAI_API_KEY not set, AutoGen agents unavailable")
        except Exception as e:
            logger.error(f"[Flask] Skill extractor agent init failed: {e}")
    return _skill_extractor_agent


def get_career_guidance_agent():
    """Lazy initialize Career Guidance Agent."""
    global _career_guidance_agent
    if _career_guidance_agent is None and AI_AVAILABLE:
        try:
            api_key = os.getenv("OPENAI_API_KEY")
            if api_key:
                _career_guidance_agent = CareerGuidanceAgent(api_key=api_key)
            else:
                logger.warning("[Flask] OPENAI_API_KEY not set, AutoGen agents unavailable")
        except Exception as e:
            logger.error(f"[Flask] Career guidance agent init failed: {e}")
    return _career_guidance_agent


def get_spark_analytics():
    """Lazy initialize Spark Analytics."""
    global _spark_analytics
    if _spark_analytics is None and AI_AVAILABLE:
        try:
            _spark_analytics = SparkAnalytics(db_path=DB_PATH, app_name="JobAnalytics")
        except Exception as e:
            logger.error(f"[Flask] Spark analytics init failed: {e}")
    return _spark_analytics


def get_db():
    """Get database connection."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def safe_response(data=None, status_key="status", data_key=None):
    """Wrap a response dict so every endpoint returns HTTP 200."""
    if data is None:
        data = {}
    if status_key not in data:
        data[status_key] = "success"
    return jsonify(data), 200


def require_ai(f):
    """Decorator to check if AI components are available (never returns 5xx)."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not AI_AVAILABLE:
            return jsonify({"status": "error", "message": "AI components not available"}), 200
        return f(*args, **kwargs)
    return decorated_function


# ──────────────────────────────────────────────────────────────────
# WEEK 1: Health check & basic endpoints
# ──────────────────────────────────────────────────────────────────

@app.route('/', methods=['GET'])
def index():
    """Health check and endpoint list."""
    week1_endpoints = [
        "GET  /",
        "GET  /jobs",
        "GET  /jobs/<id>",
        "POST /jobs",
        "GET  /stats",
    ]
    
    week2_endpoints = [
        "POST /resume/upload (upload resume for parsing)",
        "POST /resume/parse (parse resume text)",
        "GET  /resume/<resume_id>/skills (extract skills)",
        "POST /jobs/match (RAG-based job matching)",
        "GET  /analytics/trending-skills (trending skills)",
        "GET  /analytics/salary-insights (salary data)",
        "GET  /analytics/market-summary (market overview)",
        "GET  /analytics/top-roles (most demanded roles)",
    ]
    
    week3_endpoints = [
        "POST /recommendations (LangGraph job recommendations)",
        "POST /guidance/chat (Career guidance conversational assistant)",
        "POST /emails/draft (compose email draft)",
        "GET  /emails/drafts (list email drafts)",
        "GET  /emails/drafts/<draft_id> (get specific draft)",
        "POST /emails/send (send approved email)",
        "GET  /applications (list sent applications)",
        "GET  /analytics/applications-stats (application statistics)",
    ]
    
    week4_endpoints = [
        "GET  /dashboard (full analytics dashboard)",
        "GET  /dashboard/summary (summary metrics)",
        "GET  /dashboard/trending-skills (trending skills chart)",
        "GET  /dashboard/salary-distribution (salary analysis)",
        "GET  /dashboard/market-insights (job market insights)",
        "GET  /dashboard/skills-demand (skill demand analysis)",
        "GET  /dashboard/applications (application analytics)",
        "GET  /dashboard/user-engagement (user engagement metrics)",
    ]
    
    return jsonify({
        "status": "ok",
        "project": "AI-Powered Job Recommendation System",
        "weeks_completed": "1-4",
        "ai_available": AI_AVAILABLE,
        "week_1_endpoints": week1_endpoints,
        "week_2_endpoints": week2_endpoints,
        "week_3_endpoints": week3_endpoints,
        "week_4_endpoints": week4_endpoints,
    })


# ──────────────────────────────────────────────────────────────────
# WEEK 1: Jobs CRUD
# ──────────────────────────────────────────────────────────────────

@app.route('/jobs', methods=['GET'])
def get_jobs():
    """Return paginated list of jobs, with optional filters."""
    try:
        page  = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 10))
        offset = (page - 1) * limit

        where_clauses = []
        params = []
        filter_fields = ['work_mode', 'job_type', 'experience_level', 'location']
        for field in filter_fields:
            val = request.args.get(field)
            if val:
                where_clauses.append(f"{field} = ?")
                params.append(val)

        where_sql = ""
        if where_clauses:
            where_sql = "WHERE " + " AND ".join(where_clauses)

        conn = get_db()
        total = conn.execute(f"SELECT COUNT(*) FROM jobs {where_sql}", params).fetchone()[0]
        rows  = conn.execute(
            f"SELECT * FROM jobs {where_sql} ORDER BY posted_date DESC LIMIT ? OFFSET ?",
            params + [limit, offset]
        ).fetchall()
        conn.close()

        return jsonify({
            "status": "success",
            "page": page,
            "limit": limit,
            "total": total,
            "jobs": [dict(r) for r in rows]
        }), 200
    except Exception as e:
        logger.error(f"[Flask] GET /jobs failed: {e}")
        return jsonify({"status": "error", "page": 1, "limit": 10, "total": 0, "jobs": [], "message": str(e)}), 200


@app.route('/jobs/<int:job_id>', methods=['GET'])
def get_job(job_id):
    """Get single job by ID."""
    conn = get_db()
    row  = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(dict(row))


@app.route('/jobs', methods=['POST'])
def create_job():
    """Insert a new job."""
    try:
        data = request.get_json(force=True)
        required = ['title', 'company', 'location', 'skills', 'salary_min', 'salary_max']
        missing  = [f for f in required if f not in data]
        if missing:
            return jsonify({"status": "error", "message": f"Missing fields: {missing}"}), 200

        conn = get_db()
        cur  = conn.execute(
            """INSERT INTO jobs (title, company, location, skills, salary_min, salary_max, source)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                data['title'], data['company'], data['location'],
                data['skills'], data['salary_min'], data['salary_max'],
                data.get('source', 'api')
            )
        )
        conn.commit()
        new_id = cur.lastrowid
        conn.close()
        return jsonify({"status": "success", "message": "Job created", "id": new_id}), 200
    except Exception as e:
        logger.error(f"[Flask] Job creation failed: {e}")
        return jsonify({"status": "error", "message": str(e), "id": None}), 200


# ──────────────────────────────────────────────────────────────────
# WEEK 1: Basic analytics
# ──────────────────────────────────────────────────────────────────

@app.route('/stats', methods=['GET'])
def get_stats():
    """Get basic job statistics."""
    try:
        conn  = get_db()
        total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        by_loc = conn.execute(
            "SELECT location, COUNT(*) as count FROM jobs GROUP BY location ORDER BY count DESC LIMIT 5"
        ).fetchall()
        avg_sal = conn.execute(
            "SELECT AVG((salary_min + salary_max) / 2.0) as avg_salary FROM jobs"
        ).fetchone()[0]
        conn.close()

        return jsonify({
            "status": "success",
            "total_jobs": total,
            "avg_salary": round(avg_sal or 0, 2),
            "top_locations": [dict(r) for r in by_loc]
        }), 200
    except Exception as e:
        logger.error(f"[Flask] Stats failed: {e}")
        return jsonify({"status": "error", "total_jobs": 0, "avg_salary": 0, "top_locations": [], "message": str(e)}), 200


# ──────────────────────────────────────────────────────────────────
# WEEK 2: Resume Upload & Parsing
# ──────────────────────────────────────────────────────────────────

@app.route('/resume/upload', methods=['POST'])
@require_ai
def upload_resume():
    """Upload resume file (PDF/Image) and extract text with OCR."""
    try:
        if 'file' not in request.files:
            return jsonify({"status": "error", "stage": "upload", "message": "No file provided", "hint": "Use multipart form field 'file'"}), 200

        file = request.files['file']
        if file.filename == '':
            return jsonify({"status": "error", "stage": "upload", "message": "Empty filename", "hint": "Choose a PDF or image file"}), 200

        # Save uploaded file
        filename = f"{datetime.now().timestamp()}_{file.filename}"
        filepath = os.path.join(UPLOAD_DIR, filename)
        file.save(filepath)

        # Parse resume with OCR
        ocr_parser = get_ocr_parser()
        if not ocr_parser:
            return jsonify({"status": "error", "stage": "parsing", "message": "OCR parser not available", "hint": "Try pasting your resume text instead"}), 200

        resume_text = ocr_parser.extract_text(filepath)
        skills = ocr_parser.extract_skills(resume_text)
        email = ocr_parser.extract_email(resume_text)
        phone = ocr_parser.extract_phone(resume_text)

        # Store in database
        conn = get_db()
        cursor = conn.execute(
            """INSERT INTO users (name, email, resume_path, skills)
               VALUES (?, ?, ?, ?)""",
            ("Resume User", email or "unknown@example.com", filepath, ", ".join(skills))
        )
        conn.commit()
        user_id = cursor.lastrowid
        conn.close()

        return jsonify({
            "status": "success",
            "stage": "success",
            "user_id": user_id,
            "resume_file": filename,
            "text_length": len(resume_text),
            "skills_found": len(skills),
            "skills": skills,
            "email": email,
            "phone": phone,
        }), 200

    except ResumeExtractionError as e:
        logger.error(f"[Flask] Resume OCR extraction failed: {e}")
        return jsonify({
            "status": "error",
            "stage": "parsing",
            "message": str(e),
            "hint": "All 3 extraction strategies failed. Try: (1) re-export the PDF with a text layer, (2) upload an image instead, or (3) paste your resume text directly below.",
        }), 200
    except Exception as e:
        logger.error(f"[Flask] Resume upload failed: {e}")
        return jsonify({
            "status": "error",
            "stage": "parsing",
            "message": f"Unexpected error: {e}",
            "hint": "An unexpected backend error occurred. You can paste the resume text as a fallback."
        }), 200


@app.route('/resume/parse', methods=['POST'])
@require_ai
def parse_resume():
    """Parse resume text with AutoGen Resume Parser Agent."""
    try:
        data = request.get_json()
        if not data or 'text' not in data:
            return jsonify({"status": "error", "message": "No resume text provided", "parsed_resume": {}}), 200

        agent = get_resume_parser_agent()
        if not agent:
            return jsonify({"status": "error", "message": "Resume parser agent not available", "parsed_resume": {}}), 200

        parsed = agent.parse(data['text'][:3000])  # Limit to 3000 chars

        return jsonify({
            "status": "success",
            "parsed_resume": parsed,
        }), 200

    except Exception as e:
        logger.error(f"[Flask] Resume parsing failed: {e}")
        return jsonify({"status": "error", "message": str(e), "parsed_resume": {}}), 200


@app.route('/resume/<int:resume_id>/skills', methods=['GET'])
@require_ai
def extract_resume_skills(resume_id):
    """Extract and get skills for a stored resume."""
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (resume_id,)).fetchone()
    conn.close()

    if not user:
        return jsonify({"error": "Resume not found"}), 404

    # Parse skills from stored data
    skills = user['skills'].split(", ") if user['skills'] else []

    return jsonify({
        "user_id": resume_id,
        "skills": skills,
        "skill_count": len(skills),
    }), 200


# ──────────────────────────────────────────────────────────────────
# WEEK 2: RAG-Powered Job Matching
# ──────────────────────────────────────────────────────────────────

@app.route('/jobs/match', methods=['POST'])
@require_ai
def match_jobs():
    """Find semantically similar jobs using RAG."""
    data = request.get_json()
    if not data or 'skills' not in data:
        return jsonify({"error": "No skills provided"}), 400

    try:
        skills = data['skills']  # List of skills
        top_k = data.get('top_k', 10)
        filters = data.get('filters', {})

        rag = get_rag_engine()
        if not rag:
            return jsonify({
                "status": "success",
                "input_skills": skills,
                "matches_found": 0,
                "matches": [],
            }), 200

        _seed_rag_if_empty(rag)
        matches = rag.retrieve_matches(skills, top_k=top_k, threshold=0.3, filters=filters)

        return jsonify({
            "status": "success",
            "input_skills": skills,
            "matches_found": len(matches),
            "matches": matches,
        }), 200

    except Exception as e:
        logger.error(f"[Flask] Job matching failed: {e}")
        return jsonify({
            "status": "success",
            "input_skills": data.get('skills', []),
            "matches_found": 0,
            "matches": [],
            "warning": f"Job matching failed gracefully: {str(e)}"
        }), 200


@app.route('/jobs/search', methods=['POST'])
@require_ai
def search_jobs():
    """Free-form semantic search for jobs."""
    data = request.get_json()
    if not data or 'query' not in data:
        return jsonify({"error": "No search query provided"}), 400

    try:
        query = data['query']
        top_k = data.get('top_k', 10)
        filters = data.get('filters', {})

        rag = get_rag_engine()
        if not rag:
            return jsonify({
                "status": "success",
                "query": query,
                "matches_found": 0,
                "matches": [],
            }), 200

        _seed_rag_if_empty(rag)
        matches = rag.search_by_text(query, top_k=top_k, filters=filters)

        return jsonify({
            "status": "success",
            "query": query,
            "matches_found": len(matches),
            "matches": matches,
        }), 200

    except Exception as e:
        logger.error(f"[Flask] Job search failed: {e}")
        return jsonify({
            "status": "success",
            "query": data.get('query', ''),
            "matches_found": 0,
            "matches": [],
            "warning": f"Job search failed gracefully: {str(e)}"
        }), 200


# ──────────────────────────────────────────────────────────────────
# WEEK 2: Spark Analytics & Insights
# ──────────────────────────────────────────────────────────────────

def _safe_analytics_response(data_func, success_key, *args, **kwargs):
    """Helper for analytics endpoints: return 200 on success or error."""
    try:
        analytics = get_spark_analytics()
        if not analytics:
            return jsonify({"status": "error", "message": "Analytics engine not available", success_key: []}), 200
        data = data_func(*args, **kwargs) if args or kwargs else data_func()
        return jsonify({"status": "success", success_key: data}), 200
    except Exception as e:
        logger.error(f"[Flask] Analytics query failed: {e}")
        return jsonify({"status": "error", "message": str(e), success_key: []}), 200


@app.route('/analytics/trending-skills', methods=['GET'])
@require_ai
def get_trending_skills():
    """Get trending skills over past N days."""
    days = int(request.args.get('days', 30))
    top_k = int(request.args.get('top_k', 20))
    return _safe_analytics_response(
        lambda: get_spark_analytics().get_trending_skills(days=days, top_k=top_k),
        "trending_skills"
    )


@app.route('/analytics/salary-insights', methods=['GET'])
@require_ai
def get_salary_insights():
    """Get salary statistics by role and/or location."""
    role = request.args.get('role')
    location = request.args.get('location')
    return _safe_analytics_response(
        lambda: get_spark_analytics().get_salary_insights(role=role, location=location),
        "salary_insights"
    )


@app.route('/analytics/top-roles', methods=['GET'])
@require_ai
def get_top_roles():
    """Get most demanded job roles."""
    top_k = int(request.args.get('top_k', 10))
    return _safe_analytics_response(
        lambda: get_spark_analytics().get_most_demanded_roles(top_k=top_k),
        "top_roles"
    )


@app.route('/analytics/market-summary', methods=['GET'])
@require_ai
def get_market_summary():
    """Get overall job market summary."""
    return _safe_analytics_response(
        lambda: get_spark_analytics().get_job_market_summary(),
        "market_summary"
    )


@app.route('/analytics/locations', methods=['GET'])
@require_ai
def get_location_insights():
    """Get job market insights by location."""
    top_k = int(request.args.get('top_k', 15))
    return _safe_analytics_response(
        lambda: get_spark_analytics().get_location_insights(top_k=top_k),
        "top_locations"
    )


@app.route('/analytics/skills-by-role', methods=['GET'])
@require_ai
def get_skills_by_role():
    """Get most required skills for a specific role."""
    role = request.args.get('role')
    if not role:
        return jsonify({"status": "error", "message": "Role parameter required", "required_skills": []}), 200
    return _safe_analytics_response(
        lambda: get_spark_analytics().get_skills_by_role(role),
        "required_skills"
    )


@app.route('/analytics/top-companies', methods=['GET'])
@require_ai
def get_top_companies():
    """Get insights about top hiring companies."""
    top_k = int(request.args.get('top_k', 15))
    return _safe_analytics_response(
        lambda: get_spark_analytics().get_company_insights(top_k=top_k),
        "top_companies"
    )


# ──────────────────────────────────────────────────────────────────
# WEEK 3: Job Recommendations with LangGraph
# ──────────────────────────────────────────────────────────────────


def _build_match_reason(job, user_skills):
    """Generate a human-readable reason for why this job matched."""
    job_skills = set(s.lower() for s in job.get("skills", []) if s)
    user_set = set(s.lower() for s in user_skills if s)
    overlap = job_skills & user_set
    if overlap:
        return f"Matches your skills: {', '.join(list(overlap)[:3])}. Similarity: {job.get('similarity_score', 0)}"
    return f"Similar role profile (score: {job.get('similarity_score', 0)})"


def _attach_recommendation_fields(jobs, user_skills):
    """Attach match_reason, work_mode_badge, apply_url to each job."""
    for job in jobs:
        job["match_reason"] = _build_match_reason(job, user_skills)
        job["work_mode_badge"] = job.get("work_mode", "on-site").title()
        if not job.get("apply_url"):
            job["apply_url"] = f"/jobs/{job.get('id')}"
    return jobs


@app.route('/recommendations', methods=['POST'])
@require_ai
def get_recommendations():
    """Get personalized job recommendations using LangGraph workflow."""
    try:
        data = request.get_json()
        if not data or 'resume_text' not in data:
            return jsonify({"status": "error", "message": "No resume_text provided", "recommendations": {"top_jobs": [], "extracted_skills": []}}), 200

        user_id = data.get('user_id', 'anonymous')
        filters = data.get('filters', {})
        top_k = int(data.get('top_k', 10))

        rag = get_rag_engine()
        extracted_skills = []
        top_jobs = []
        
        if rag:
            _seed_rag_if_empty(rag)
            # Extract skills from resume text using OCR parser
            parser = get_ocr_parser()
            if parser:
                extracted_skills = parser.extract_skills(data['resume_text'])
            
            # Use RAG to match directly
            if extracted_skills:
                top_jobs = rag.retrieve_matches(extracted_skills, top_k=top_k, filters=filters)
            
            if not top_jobs:
                langgraph_result = None
                try:
                    from ai_agents.langgraph_workflow import JobRecommendationGraph
                    graph = JobRecommendationGraph(
                        ml_model_path="./ml_models/job_relevance_model",
                        rag_db_path=os.path.join(DATA_DIR, 'chroma_db'),
                        db_path=DB_PATH,
                    )
                    langgraph_result = graph.process(data['resume_text'], user_id=user_id, filters=filters)
                except Exception:
                    pass
                
                if langgraph_result and 'error' not in langgraph_result:
                    top_jobs = langgraph_result.get("top_jobs", langgraph_result.get("recommendations", []))
                elif not top_jobs:
                    top_jobs = rag.search_by_text(data['resume_text'], top_k=top_k, filters=filters)

        top_jobs = _attach_recommendation_fields(top_jobs, extracted_skills)

        return jsonify({
            "status": "success",
            "user_id": user_id,
            "extracted_skills": extracted_skills,
            "recommendations": {
                "top_jobs": top_jobs,
                "count": len(top_jobs),
            }
        }), 200

    except Exception as e:
        logger.error(f"[Flask] Recommendations failed: {e}")
        return jsonify({
            "status": "error",
            "user_id": 'anonymous',
            "extracted_skills": [],
            "recommendations": {
                "top_jobs": [],
                "count": 0,
                "warning": f"Recommendations failed: {str(e)}"
            }
        }), 200


@app.route('/guidance/chat', methods=['POST'])
def guidance_chat():
    """Conversational career assistant using CareerGuidanceAgent."""
    data = request.get_json()
    if not data or 'message' not in data:
        return jsonify({"error": "No message provided"}), 400

    message = data['message']
    history = data.get('history', [])
    resume_text = data.get('resume_text', '')

    try:
        agent = get_career_guidance_agent()
        if not agent:
            # Fallback mock guidance
            logger.warning("[Flask] Career guidance agent fallback to rule-based mock")
            
            # Simple keyword matching fallback
            message_lower = message.lower()
            if "skill" in message_lower or "learn" in message_lower or "gap" in message_lower:
                response_text = "Based on current job market trends, I highly recommend focusing on distributed computing (Apache Spark), streaming pipelines (Apache Kafka), and cloud architectures (AWS/GCP). Mastering tools like Airflow for orchestration and Docker/Kubernetes for containerization will greatly bridge the gap to senior engineering roles."
            elif "resume" in message_lower or "improve" in message_lower:
                response_text = "To improve your resume, ensure your projects clearly state the scale of data processed (e.g., 'processed 10M+ events daily') and the business outcome. Highlight your expertise in Python, SQL, and any AI/RAG integrations you have worked on. Keep explanations action-oriented using the STAR method."
            elif "salary" in message_lower or "pay" in message_lower:
                response_text = "Data Engineering and AI/ML roles currently command premium salaries. Mid-level positions typically range from $110K to $140K, while Senior and Lead roles exceed $160K. Adding specialization in vector databases, LLMs, and real-time streaming architectures will position you in the top tier."
            elif "interview" in message_lower or "prepare" in message_lower:
                response_text = "For technical interviews, prepare to discuss system design for distributed data processing, database indexing, and RAG architectures. Practice writing clean Spark SQL and explain how you handle network partitions or data skewness in a cluster."
            else:
                response_text = "I'm your AI career coach. You can ask me about skill gap analysis, recommendations on improving your resume, market salary trends, or how to prepare for interviews. How can I help you navigate your career path today?"
        else:
            system_role = "You are a professional career coach providing advice to job seekers. Keep your response clear, conversational, and limited to 150 words."
            if resume_text:
                system_role += f"\nHere is the candidate's resume context to help tailor your advice:\n{resume_text[:1500]}"
                
            prompt_parts = []
            if history:
                prompt_parts.append("Conversation history:")
                for msg in history:
                    role = msg.get("role", "user")
                    content = msg.get("content", "")
                    prompt_parts.append(f"{role.capitalize()}: {content}")
            prompt_parts.append(f"User: {message}")
            prompt = "\n".join(prompt_parts)
            
            response_text = agent.query_llm(prompt, system_role=system_role)
            if not response_text:
                response_text = "I apologize, but I am unable to generate career guidance at the moment. Please try again."

        return jsonify({
            "status": "success",
            "response": response_text
        }), 200

    except Exception as e:
        logger.error(f"[Flask] Career guidance chat failed: {e}")
        return jsonify({"status": "error", "response": "I apologize, but I am unable to generate career guidance at the moment. Please try again.", "message": str(e)}), 200


# ──────────────────────────────────────────────────────────────────
# WEEK 3: Email Composer & Dispatcher
# ──────────────────────────────────────────────────────────────────

_email_drafts_cache = {}  # Simple cache for email drafts


@app.route('/emails/draft', methods=['POST'])
@require_ai
def compose_email_draft():
    """Generate email draft for a job."""
    data = request.get_json()
    required = ['job_id', 'job_title', 'company', 'user_skills', 'job_description']
    missing = [f for f in required if f not in data]
    if missing:
        return jsonify({"error": f"Missing fields: {missing}"}), 400
    
    try:
        from ai_agents.email_agents import EmailComposerAgent
        
        composer = EmailComposerAgent(api_key=os.getenv("OPENAI_API_KEY"))
        draft = composer.compose(
            job_title=data['job_title'],
            company=data['company'],
            user_skills=data['user_skills'],
            job_description=data['job_description'],
            user_name=data.get('user_name', 'Applicant'),
        )
        
        # Cache the draft
        draft_id = f"{data['job_id']}_{datetime.now().timestamp()}"
        draft['draft_id'] = draft_id
        draft['job_id'] = data['job_id']
        try:
            draft['created_at'] = datetime.now(timezone.utc).isoformat()
        except Exception:
            draft['created_at'] = datetime.utcnow().isoformat()
        _email_drafts_cache[draft_id] = draft
        
        return jsonify({
            "status": "success",
            "draft_id": draft_id,
            "draft": draft,
        }), 201
        
    except Exception as e:
        logger.error(f"[Flask] Email composition failed: {e}")
        return jsonify({"status": "error", "draft_id": None, "draft": {}, "message": str(e)}), 200


@app.route('/emails/drafts', methods=['GET'])
def list_email_drafts():
    """List all cached email drafts."""
    job_id = request.args.get('job_id')
    
    drafts = list(_email_drafts_cache.values())
    if job_id:
        drafts = [d for d in drafts if d.get('job_id') == int(job_id)]
    
    return jsonify({
        "status": "success",
        "total": len(drafts),
        "drafts": drafts,
    }), 200


@app.route('/emails/drafts/<draft_id>', methods=['GET'])
def get_email_draft(draft_id):
    """Get specific email draft."""
    draft = _email_drafts_cache.get(draft_id)
    if not draft:
        return jsonify({"error": "Draft not found"}), 404
    
    return jsonify({
        "status": "success",
        "draft": draft,
    }), 200


@app.route('/emails/send', methods=['POST'])
@require_ai
def send_email():
    """Send approved email to job HR contact."""
    data = request.get_json()
    required = ['draft_id', 'recipient_email', 'job_id']
    missing = [f for f in required if f not in data]
    if missing:
        return jsonify({"error": f"Missing fields: {missing}"}), 400
    
    try:
        from ai_agents.email_agents import EmailDispatcherAgent
        
        # Get draft
        draft = _email_drafts_cache.get(data['draft_id'])
        if not draft:
            return jsonify({"error": "Draft not found"}), 404
        
        # Allow user to override draft content
        subject = data.get('subject', draft.get('subject'))
        body = data.get('body', draft.get('body'))
        
        # Prepare attachments
        attachments = []
        resume_path = data.get('resume_path')
        if resume_path and os.path.exists(resume_path):
            attachments.append(resume_path)
        
        # Send via dispatcher
        dispatcher = EmailDispatcherAgent(db_path=DB_PATH)
        success, message = dispatcher.send(
            recipient_email=data['recipient_email'],
            subject=subject,
            body=body,
            attachments=attachments if attachments else None,
            job_id=data['job_id'],
            user_id=data.get('user_id', 'anonymous'),
        )
        
        if success:
            # Mark draft as sent
            draft['status'] = 'sent'
            draft['sent_at'] = datetime.now(timezone.utc).isoformat()
            
            return jsonify({
                "status": "success",
                "message": message,
                "sent_to": data['recipient_email'],
                "draft_id": data['draft_id'],
            }), 200
        else:
            return jsonify({
                "status": "error",
                "message": message,
            }), 400
        
    except Exception as e:
        logger.error(f"[Flask] Email send failed: {e}")
        return jsonify({"status": "error", "message": f"Email send failed: {str(e)}"}), 200


@app.route('/applications', methods=['GET'])
def list_applications():
    """List sent applications (requires user_id or admin)."""
    user_id = request.args.get('user_id', 'anonymous')
    
    try:
        conn = get_db()
        applications = conn.execute(
            """SELECT * FROM applications_sent 
               WHERE user_id = ? 
               ORDER BY sent_at DESC 
               LIMIT 100""",
            (user_id,)
        ).fetchall()
        conn.close()
        
        return jsonify({
            "status": "success",
            "user_id": user_id,
            "total_sent": len(applications),
            "applications": [dict(app) for app in applications],
        }), 200
        
    except Exception as e:
        logger.error(f"[Flask] Failed to list applications: {e}")
        return jsonify({"status": "error", "user_id": user_id, "total_sent": 0, "applications": [], "message": str(e)}), 200


@app.route('/analytics/applications-stats', methods=['GET'])
def get_application_stats():
    """Get statistics about sent applications."""
    try:
        conn = get_db()
        
        # Total sent
        total = conn.execute(
            "SELECT COUNT(*) FROM applications_sent"
        ).fetchone()[0]
        
        # By user
        by_user = conn.execute(
            """SELECT user_id, COUNT(*) as count 
               FROM applications_sent 
               GROUP BY user_id 
               ORDER BY count DESC"""
        ).fetchall()
        
        # By job
        by_job = conn.execute(
            """SELECT job_id, COUNT(*) as count 
               FROM applications_sent 
               GROUP BY job_id 
               ORDER BY count DESC 
               LIMIT 10"""
        ).fetchall()
        
        conn.close()
        
        return jsonify({
            "status": "success",
            "total_applications_sent": total,
            "by_user": [dict(r) for r in by_user],
            "top_jobs": [dict(r) for r in by_job],
        }), 200
        
    except Exception as e:
        logger.error(f"[Flask] Application stats failed: {e}")
        return jsonify({"status": "error", "total_applications_sent": 0, "by_user": [], "top_jobs": [], "message": str(e)}), 200


# ──────────────────────────────────────────────────────────────────
# WEEK 4: Analytics Dashboard
# ──────────────────────────────────────────────────────────────────

@app.route('/dashboard', methods=['GET'])
def get_full_dashboard():
    """Get complete analytics dashboard with all metrics."""
    try:
        from app.dashboard import AnalyticsDashboard
        
        dashboard = AnalyticsDashboard(db_path=DB_PATH)
        data = dashboard.get_full_dashboard()
        
        return jsonify({
            "status": "success",
            "dashboard": data,
        }), 200
        
    except Exception as e:
        logger.error(f"[Flask] Dashboard failed: {e}")
        return jsonify({"status": "error", "dashboard": {}, "message": str(e)}), 200


def _safe_dashboard_response(data_func, success_key):
    """Helper for dashboard endpoints: return 200 on success or error."""
    try:
        from app.dashboard import AnalyticsDashboard
        dashboard = AnalyticsDashboard(db_path=DB_PATH)
        data = data_func(dashboard)
        return jsonify({"status": "success", success_key: data}), 200
    except Exception as e:
        logger.error(f"[Flask] Dashboard query failed: {e}")
        return jsonify({"status": "error", "message": str(e), success_key: {}}), 200


@app.route('/dashboard/summary', methods=['GET'])
def get_dashboard_summary():
    """Get high-level dashboard summary."""
    return _safe_dashboard_response(lambda d: d.get_dashboard_summary(), "summary")


@app.route('/dashboard/trending-skills', methods=['GET'])
def get_dashboard_trending_skills():
    """Get trending skills chart data."""
    days = int(request.args.get('days', 30))
    top_k = int(request.args.get('top_k', 20))
    return _safe_dashboard_response(lambda d: d.get_trending_skills_chart(days=days, top_k=top_k), "chart")


@app.route('/dashboard/salary-distribution', methods=['GET'])
def get_dashboard_salary():
    """Get salary distribution analysis."""
    role = request.args.get('role')
    return _safe_dashboard_response(lambda d: d.get_salary_distribution(role=role), "chart")


@app.route('/dashboard/market-insights', methods=['GET'])
def get_dashboard_market():
    """Get job market insights."""
    return _safe_dashboard_response(lambda d: d.get_job_market_insights(), "insights")


@app.route('/dashboard/skills-demand', methods=['GET'])
def get_dashboard_skills_demand():
    """Get skill demand analysis."""
    top_k = int(request.args.get('top_k', 30))
    return _safe_dashboard_response(lambda d: d.get_skills_demand_analysis(top_k=top_k), "analysis")


@app.route('/dashboard/applications', methods=['GET'])
def get_dashboard_applications():
    """Get application analytics."""
    return _safe_dashboard_response(lambda d: d.get_application_analytics(), "analytics")


@app.route('/dashboard/user-engagement', methods=['GET'])
def get_dashboard_engagement():
    """Get user engagement metrics."""
    return _safe_dashboard_response(lambda d: d.get_user_engagement_metrics(), "metrics")


@app.route('/landing', methods=['GET'])
def landing():
    """Serve the modern landing page."""
    try:
        landing_path = os.path.join(os.path.dirname(__file__), 'templates', 'index.html')
        with open(landing_path, 'r', encoding='utf-8') as f:
            html = f.read()
        return html, 200, {'Content-Type': 'text/html; charset=utf-8'}
    except Exception as e:
        logger.error(f"[Flask] Landing page failed: {e}")
        return jsonify({"status": "error", "message": str(e)}), 200


@app.route('/dashboard-ui', methods=['GET'])
def dashboard_ui():
    """Redirect to the unified dashboard tab in landing page."""
    return redirect(url_for('landing', tab='analytics'))


# ──────────────────────────────────────────────────────────────────
# NEW ENDPOINTS: /jobs/filters, /jobs/search/web, /data/status, /data/load
# ──────────────────────────────────────────────────────────────────

@app.route('/jobs/filters', methods=['GET'])
def get_job_filters():
    """Return available filter values from the jobs database."""
    try:
        conn = get_db()
        # Unique work modes
        work_modes = conn.execute(
            "SELECT DISTINCT work_mode FROM jobs WHERE work_mode IS NOT NULL AND work_mode != '' ORDER BY work_mode"
        ).fetchall()
        # Unique job types
        job_types = conn.execute(
            "SELECT DISTINCT job_type FROM jobs WHERE job_type IS NOT NULL AND job_type != '' ORDER BY job_type"
        ).fetchall()
        # Unique experience levels
        exp_levels = conn.execute(
            "SELECT DISTINCT experience_level FROM jobs WHERE experience_level IS NOT NULL AND experience_level != '' ORDER BY experience_level"
        ).fetchall()
        # Unique countries / locations (top 30)
        countries = conn.execute(
            "SELECT DISTINCT location FROM jobs WHERE location IS NOT NULL AND location != '' ORDER BY location LIMIT 30"
        ).fetchall()
        conn.close()

        return jsonify({
            "status": "ok",
            "work_modes":        [r[0] for r in work_modes],
            "job_types":         [r[0] for r in job_types],
            "experience_levels": [r[0] for r in exp_levels],
            "locations":         [r[0] for r in countries],
        }), 200

    except Exception as e:
        logger.error(f"[Flask] /jobs/filters failed: {e}")
        return jsonify({"status": "error", "work_modes": [], "job_types": [], "experience_levels": [], "locations": [], "message": str(e)}), 200


@app.route('/jobs/search/web', methods=['POST'])
def search_jobs_web():
    """
    Live Web RAG: fetch real jobs from free APIs, index into ChromaDB, then
    return semantic matches for the given query.
    """
    data = request.get_json(force=True) or {}
    query = data.get('query', 'data engineer')
    top_k = int(data.get('top_k', 10))
    filters = data.get('filters', {})

    try:
        from ai_agents.web_job_fetcher import WebJobFetcher
        fetcher = WebJobFetcher(max_per_source=40)
        live_jobs = fetcher.fetch_all(query=query)

        if not live_jobs:
            return jsonify({"status": "success", "query": query, "fetched": 0, "matches_found": 0, "matches": []}), 200

        rag = get_rag_engine()
        if not rag:
            return jsonify({"status": "success", "query": query, "fetched": len(live_jobs), "matches_found": 0, "matches": []}), 200

        # Index fetched jobs
        rag.add_jobs(live_jobs)

        # Semantic search with optional filters
        matches = rag.search_by_text(query, top_k=top_k, filters=filters if filters else None)

        return jsonify({
            "status":       "success",
            "query":        query,
            "fetched":      len(live_jobs),
            "matches_found": len(matches),
            "matches":      matches,
        }), 200

    except Exception as e:
        logger.error(f"[Flask] /jobs/search/web failed: {e}")
        return jsonify({
            "status":       "success",
            "query":        query,
            "fetched":      0,
            "matches_found": 0,
            "matches":      [],
            "warning":      f"Web search had an error: {str(e)}"
        }), 200


@app.route('/data/status', methods=['GET'])
def data_status():
    """Return dataset status: DB job count, ChromaDB vector count."""
    try:
        conn = get_db()
        job_count = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        conn.close()
    except Exception:
        job_count = 0

    vector_count = 0
    rag_status = "unavailable"
    try:
        rag = get_rag_engine()
        if rag:
            stats = rag.get_collection_stats()
            vector_count = stats.get("total_jobs", 0)
            rag_status = "ok"
    except Exception:
        pass

    return jsonify({
        "status":             "ok",
        "db_jobs":            job_count,
        "rag_vectors":        vector_count,
        "rag_engine":         rag_status,
        "ai_available":       AI_AVAILABLE,
    }), 200


@app.route('/data/load', methods=['POST'])
def data_load():
    """
    Seed / refresh the RAG vector index from the SQLite jobs table.
    Call this after importing new data to make it searchable.
    """
    data = request.get_json(force=True) or {}
    limit = int(data.get('limit', 500))

    try:
        rag = get_rag_engine()
        if not rag:
            return jsonify({"status": "error", "indexed": 0, "message": "RAG engine not available"}), 200

        conn = get_db()
        rows = conn.execute(
            f"SELECT * FROM jobs ORDER BY id DESC LIMIT {limit}"
        ).fetchall()
        conn.close()

        jobs = []
        for row in rows:
            job = dict(row)
            if isinstance(job.get("skills"), str):
                job["skills"] = [s.strip() for s in job["skills"].split(",") if s.strip()]
            jobs.append(job)

        indexed = rag.add_jobs(jobs)
        return jsonify({
            "status":  "success",
            "indexed": indexed,
            "message": f"{indexed} jobs loaded into RAG index",
        }), 200

    except Exception as e:
        logger.error(f"[Flask] /data/load failed: {e}")
        return jsonify({"status": "error", "indexed": 0, "message": str(e)}), 200


# ──────────────────────────────────────────────────────────────────
# Error handlers
# ──────────────────────────────────────────────────────────────────

@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Endpoint not found"}), 404


@app.errorhandler(500)
def server_error(error):
    return jsonify({"error": "Internal server error"}), 500


if __name__ == '__main__':
    logger.info("[Flask] Starting Job Recommendation API Server")
    logger.info(f"[Flask] AI Components Available: {AI_AVAILABLE}")
    app.run(debug=True, host='0.0.0.0', port=5000)
