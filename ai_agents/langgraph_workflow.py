"""
Week 3 – LangGraph Stateful Workflow
====================================
Multi-agent stateful graph for job recommendation and application:
- Resume Parser Node: Extract text from uploaded resume
- Skill Extractor Node: Identify skills using LLM
- RAG Retrieval Node: Query Vector DB for similar jobs
- Ranker Node: Combine MLlib + RAG scores for final ranking
- Email Composer Node: Draft application emails
- Email Dispatch Node: Send emails to HR contacts
- Response Composer Node: Format results for API

Architecture:
  Uploaded Resume
    ↓
  [Resume Parser Node]
    ↓
  [Skill Extractor Node]
    ↓
  [RAG Retrieval Node] ← Vector DB
    ↓
  [Ranker Node] ← Spark MLlib model
    ↓
  [Email Composer Node] (optional)
    ↓
  [Email Dispatch Node] (optional, user approval)
    ↓
  [Response Composer Node]
    ↓
  Return to API / UI

Usage:
  graph = JobRecommendationGraph(
    ml_model_path="./ml_models/job_relevance_model",
    rag_db_path="./data/chroma_db",
    db_path="./sql/jobs.db",
  )
  result = graph.process(resume_text, user_id="user123")
"""

import os
import json
import logging
from typing import Optional, Dict, Any, List, TypedDict
from datetime import datetime, timezone
import sqlite3

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Try importing LangGraph
try:
    from langgraph.graph import StateGraph, START, END
    from langgraph.graph.graph import CompiledGraph
    LANGGRAPH_AVAILABLE = True
except ImportError:
    LANGGRAPH_AVAILABLE = False
    CompiledGraph = Any
    logger.warning("langgraph not installed. Install with: pip install langgraph")

try:
    from langchain.text_splitter import RecursiveCharacterTextSplitter
    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False

# Local imports
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

try:
    from ai_agents import ResumeOCRParser, RAGEngine, SkillExtractorAgent, CareerGuidanceAgent
    from spark_jobs.mllib_classification import MLlibClassificationPipeline
    AI_AVAILABLE = True
except ImportError:
    AI_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
# State Definition
# ─────────────────────────────────────────────────────────────────────────────

class JobRecommendationState(TypedDict):
    """State schema for the job recommendation workflow."""
    user_id: str
    resume_text: str
    extracted_skills: List[str]
    job_matches: List[Dict[str, Any]]
    ranked_jobs: List[Dict[str, Any]]
    email_drafts: List[Dict[str, Any]]
    career_guidance: Dict[str, Any]
    final_response: Dict[str, Any]
    filters: Dict[str, str]
    errors: List[str]


# ─────────────────────────────────────────────────────────────────────────────
# Node Functions
# ─────────────────────────────────────────────────────────────────────────────

def resume_parser_node(state: JobRecommendationState) -> JobRecommendationState:
    """
    Parse resume text.
    Input: state["resume_text"] (already extracted, could be from OCR)
    Output: state["resume_text"] (normalized)
    """
    logger.info(f"[Resume Parser] Processing resume for user {state['user_id']}")

    resume_text = state.get("resume_text", "").strip()

    if not resume_text:
        state["errors"].append("No resume text provided")
        return state

    # Basic normalization
    resume_text = " ".join(resume_text.split())

    logger.info(f"[Resume Parser] Parsed {len(resume_text)} characters")
    state["resume_text"] = resume_text

    return state


def skill_extractor_node(state: JobRecommendationState) -> JobRecommendationState:
    """
    Extract skills from resume using AutoGen agent.
    Input: state["resume_text"]
    Output: state["extracted_skills"]
    """
    logger.info(f"[Skill Extractor] Extracting skills for user {state['user_id']}")

    if not state.get("resume_text"):
        state["errors"].append("No resume text to extract skills from")
        return state

    try:
        if not AI_AVAILABLE:
            logger.warning("[Skill Extractor] AI agents not available, using fallback")
            # Fallback: simple keyword extraction
            skill_keywords = [
                "Python", "Spark", "Kafka", "SQL", "Docker", "Kubernetes",
                "TensorFlow", "PyTorch", "React", "JavaScript", "Node.js",
                "AWS", "Azure", "GCP", "Scala", "Java", "C++", "Go",
                "Statistics", "Machine Learning", "Data Analysis", "ETL",
            ]
            resume_upper = state["resume_text"].upper()
            extracted = [
                skill for skill in skill_keywords
                if skill.upper() in resume_upper
            ]
        else:
            # Use SkillExtractorAgent
            agent = SkillExtractorAgent(api_key=os.getenv("OPENAI_API_KEY"))
            extracted = agent.extract(state["resume_text"])

        state["extracted_skills"] = extracted
        logger.info(f"[Skill Extractor] Extracted {len(extracted)} skills: {extracted}")

    except Exception as e:
        logger.error(f"[Skill Extractor] Error: {e}")
        state["errors"].append(f"Skill extraction failed: {e}")

    return state


def rag_retrieval_node(state: JobRecommendationState) -> JobRecommendationState:
    """
    Retrieve similar jobs from Vector DB using RAG.
    Input: state["resume_text"], state["filters"]
    Output: state["job_matches"]
    """
    logger.info(f"[RAG Retrieval] Searching for matching jobs with filters: {state.get('filters')}")

    if not state.get("resume_text"):
        state["errors"].append("No resume text for RAG retrieval")
        return state

    try:
        if not AI_AVAILABLE:
            logger.warning("[RAG Retrieval] RAG engine not available")
            state["job_matches"] = []
            return state

        rag = RAGEngine()
        # Pass filters to RAG search
        matches = rag.search(
            state["resume_text"], 
            top_k=20, 
            filters=state.get("filters")
        )

        state["job_matches"] = matches
        logger.info(f"[RAG Retrieval] Found {len(matches)} matching jobs")

    except Exception as e:
        logger.error(f"[RAG Retrieval] Error: {e}")
        state["errors"].append(f"RAG retrieval failed: {e}")

    return state


def ranker_node(
    state: JobRecommendationState,
    ml_pipeline: Optional['MLlibClassificationPipeline'] = None
) -> JobRecommendationState:
    """
    Rank jobs combining MLlib scores and RAG scores.
    Input: state["job_matches"], state["resume_text"]
    Output: state["ranked_jobs"]
    """
    logger.info(f"[Ranker] Ranking {len(state.get('job_matches', []))} jobs")

    if not state.get("job_matches"):
        logger.warning("[Ranker] No jobs to rank")
        state["ranked_jobs"] = []
        return state

    try:
        ranked = []

        for idx, job in enumerate(state["job_matches"]):
            # RAG score (already provided)
            rag_score = job.get("score", 0.0)  # 0-1

            # MLlib score (if model available)
            ml_score = 0.5  # Default
            if ml_pipeline:
                try:
                    job_desc = job.get("title", "") + " " + job.get("description", "")
                    pred, prob = ml_pipeline.predict_relevance(job_desc, state["resume_text"])
                    ml_score = prob if pred == 1 else (1 - prob)
                except Exception as e:
                    logger.warning(f"[Ranker] MLlib scoring failed: {e}")

            # Combined score: weighted average
            combined_score = 0.5 * rag_score + 0.5 * ml_score

            ranked_job = {
                **job,
                "ml_score": float(ml_score),
                "rag_score": float(rag_score),
                "combined_score": float(combined_score),
                "rank": idx + 1,
            }
            ranked.append(ranked_job)

        # Sort by combined_score descending
        ranked.sort(key=lambda x: x["combined_score"], reverse=True)
        for idx, job in enumerate(ranked):
            job["rank"] = idx + 1

        state["ranked_jobs"] = ranked
        logger.info(f"[Ranker] Ranked {len(ranked)} jobs")

    except Exception as e:
        logger.error(f"[Ranker] Error: {e}")
        state["errors"].append(f"Job ranking failed: {e}")

    return state


def email_composer_node(state: JobRecommendationState) -> JobRecommendationState:
    """
    Compose email drafts for top matched jobs (optional).
    Input: state["ranked_jobs"], state["extracted_skills"]
    Output: state["email_drafts"]
    """
    logger.info(f"[Email Composer] Drafting emails for top jobs")

    try:
        drafts = []

        # Only draft for top 5 jobs
        for job in state.get("ranked_jobs", [])[:5]:
            if job.get("combined_score", 0) < 0.5:
                continue  # Skip low-confidence matches

            draft = {
                "job_id": job.get("job_id"),
                "job_title": job.get("title"),
                "company": job.get("company"),
                "subject": f"Application for {job.get('title')} at {job.get('company')}",
                "body": _compose_email_body(job, state["extracted_skills"]),
                "status": "draft",
            }
            drafts.append(draft)

        state["email_drafts"] = drafts
        logger.info(f"[Email Composer] Created {len(drafts)} email drafts")

    except Exception as e:
        logger.error(f"[Email Composer] Error: {e}")
        state["errors"].append(f"Email composition failed: {e}")

    return state


def _compose_email_body(job: Dict, skills: List[str]) -> str:
    """Compose professional email body."""
    skills_str = ", ".join(skills[:5])
    body = f"""Dear Hiring Manager,

I am writing to express my interest in the {job.get('title')} position at {job.get('company')}.

My background includes expertise in: {skills_str}

I am confident that my skills and experience make me an excellent fit for this role. I would welcome the opportunity to discuss how I can contribute to your team.

Thank you for considering my application. I look forward to hearing from you.

Best regards,
[User Name]"""
    return body


def email_dispatch_node(state: JobRecommendationState) -> JobRecommendationState:
    """
    Dispatch emails (only after user approval).
    Input: state["email_drafts"] (with approval_requested=True)
    Output: state (with email_status updated)
    
    Note: In production, this would wait for user approval through the API.
    """
    logger.info(f"[Email Dispatch] Ready to send {len(state.get('email_drafts', []))} emails")

    # In production: This node would be triggered via API after user approval
    # For now, just log ready status

    return state


def career_guidance_node(state: JobRecommendationState) -> JobRecommendationState:
    """
    Generate career development plan, recommend next roles, and identify skill gaps.
    Input: state["resume_text"], state["ranked_jobs"]
    Output: state["career_guidance"]
    """
    logger.info(f"[Career Guidance] Generating plan and identifying gaps for user {state['user_id']}")
    
    state["career_guidance"] = {
        "development_plan": {},
        "next_roles": [],
        "skill_gaps": {}
    }
    
    if not state.get("resume_text"):
        state["errors"].append("No resume text for career guidance")
        return state
        
    try:
        if not AI_AVAILABLE:
            logger.warning("[Career Guidance] AI agents not available for guidance")
            return state
            
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            logger.warning("[Career Guidance] OPENAI_API_KEY not set, using mock guidance")
            state["career_guidance"] = {
                "development_plan": {
                    "current_level": "Mid Level",
                    "target_role": "Senior Developer / Architect",
                    "milestones": [
                        {"timeline": "Months 1-2", "achievement": "Master Spark & Big Data analytics"},
                        {"timeline": "Months 3-4", "achievement": "Implement containerized deployments (Docker/Kubernetes)"},
                        {"timeline": "Months 5-6", "achievement": "Lead a high-throughput streaming project"}
                    ],
                    "recommended_actions": [
                        "Complete Apache Spark structured streaming training",
                        "Study advanced system design patterns for distributed pipelines",
                        "Obtain Cloud Solutions Architect certification"
                    ],
                    "resources": ["Databricks Developer Academy", "System Design Primer", "AWS Certified Solutions Architect Course"]
                },
                "next_roles": [
                    {
                        "role_title": "Senior Data Engineer",
                        "why_suitable": "Matches your strong fundamentals in Spark and Kafka.",
                        "required_skills": "Airflow, Databricks, Kubernetes",
                        "growth_potential": "High"
                    },
                    {
                        "role_title": "Cloud Data Architect",
                        "why_suitable": "Leverages your design skills on AWS/GCP data platforms.",
                        "required_skills": "Terraform, Snowflake, Cloud Security",
                        "growth_potential": "Excellent"
                    }
                ],
                "skill_gaps": {
                    "missing_skills": ["Airflow", "Kubernetes", "Snowflake"],
                    "required_for_role": "High-throughput data engineering roles require orchestration and container scheduling.",
                    "learning_priority": "High",
                    "suggested_resources": ["Apache Airflow Official Guide", "Kubernetes Up & Running Book"]
                }
            }
            return state

        # Initialize CareerGuidanceAgent
        guidance_agent = CareerGuidanceAgent(api_key=api_key)
        
        # Get target career goal based on resume/skills if possible
        career_goal = "Senior Data / ML Architect"
        if state.get("extracted_skills"):
            main_skills = state["extracted_skills"]
            if isinstance(main_skills, dict):
                flat_skills = []
                for v in main_skills.values():
                    if isinstance(v, list):
                        flat_skills.extend(v)
                skills_list = flat_skills
            else:
                skills_list = main_skills
            
            if any(s.lower() in ['spark', 'kafka', 'hadoop', 'etl'] for s in skills_list):
                career_goal = "Lead Data Engineer / Big Data Architect"
            elif any(s.lower() in ['pytorch', 'tensorflow', 'machine learning'] for s in skills_list):
                career_goal = "Senior Machine Learning Engineer / AI Architect"
                
        # Generate development plan
        plan = guidance_agent.generate_development_plan(
            resume_text=state["resume_text"],
            career_goal=career_goal,
            timeframe_months=6
        )
        
        # Suggest next roles
        roles = guidance_agent.recommend_next_roles(resume_text=state["resume_text"])
        
        # Identify skill gaps using the top job as reference
        gaps = {}
        if state.get("ranked_jobs") and len(state["ranked_jobs"]) > 0:
            top_job = state["ranked_jobs"][0]
            top_job_desc = f"Title: {top_job.get('title')}\nDescription: {top_job.get('document', '')}"
            skill_agent = SkillExtractorAgent(api_key=api_key)
            gaps = skill_agent.identify_skill_gaps(state["resume_text"], top_job_desc)
            
        state["career_guidance"] = {
            "development_plan": plan,
            "next_roles": roles,
            "skill_gaps": gaps
        }
        logger.info(f"[Career Guidance] Successfully generated development plan and skill gaps")
        
    except Exception as e:
        logger.error(f"[Career Guidance] Node execution failed: {e}")
        state["errors"].append(f"Career guidance node failed: {e}")
        
    return state


def _generate_match_reason(job: Dict[str, Any], user_skills: List[str]) -> str:
    job_skills_val = job.get("skills", [])
    if isinstance(job_skills_val, str):
        job_skills = [s.strip() for s in job_skills_val.split(",") if s.strip()]
    elif isinstance(job_skills_val, list):
        job_skills = [str(s).strip() for s in job_skills_val]
    else:
        job_skills = []
    
    overlap = [s for s in user_skills if any(s.lower() == js.lower() for js in job_skills)]
    
    if overlap:
        return f"Matches your skills in {', '.join(overlap[:3])} with strong semantic relevance."
    return f"Matches your career profile for {job.get('title', 'this')} role."


def response_composer_node(state: JobRecommendationState) -> JobRecommendationState:
    """
    Compose final response for API.
    Input: state (all accumulated data)
    Output: state["final_response"]
    """
    logger.info(f"[Response Composer] Composing final response")

    final_response = {
        "user_id": state.get("user_id"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "extracted_skills": state.get("extracted_skills", []),
        "top_jobs": [
            {
                "id": job.get("id") or job.get("job_id"),
                "rank": job.get("rank"),
                "title": job.get("title"),
                "company": job.get("company"),
                "location": job.get("location"),
                "work_mode": job.get("work_mode", ""),
                "job_type": job.get("job_type", ""),
                "experience_level": job.get("experience_level", ""),
                "apply_url": job.get("apply_url", ""),
                "skills": job.get("skills", ""),
                "combined_score": job.get("combined_score"),
                "rag_score": job.get("rag_score"),
                "ml_score": job.get("ml_score"),
                "salary_range": {
                    "min": job.get("salary_min"),
                    "max": job.get("salary_max"),
                },
                "match_reason": _generate_match_reason(job, state.get("extracted_skills", [])),
            }
            for job in state.get("ranked_jobs", [])[:10]
        ],
        "email_drafts": state.get("email_drafts", []),
        "career_guidance": state.get("career_guidance", {}),
        "errors": state.get("errors", []),
    }

    state["final_response"] = final_response
    logger.info(f"[Response Composer] Response ready with {len(final_response['top_jobs'])} jobs")

    return state


# ─────────────────────────────────────────────────────────────────────────────
# Graph Builder
# ─────────────────────────────────────────────────────────────────────────────

class JobRecommendationGraph:
    """Build and execute the job recommendation workflow."""

    def __init__(
        self,
        ml_model_path: Optional[str] = None,
        rag_db_path: Optional[str] = None,
        db_path: str = "./sql/jobs.db",
    ):
        """
        Initialize the workflow graph.

        Args:
            ml_model_path: Path to saved MLlib model
            rag_db_path: Path to ChromaDB vector database
            db_path: Path to SQLite database
        """
        self.ml_pipeline: Optional[MLlibClassificationPipeline] = None
        self.rag_engine: Optional[RAGEngine] = None
        self.db_path = os.path.abspath(db_path)

        # Load ML model if available
        if ml_model_path and AI_AVAILABLE:
            try:
                self.ml_pipeline = MLlibClassificationPipeline()
                self.ml_pipeline.load_model(ml_model_path)
                logger.info(f"[Graph] Loaded ML model from {ml_model_path}")
            except Exception as e:
                logger.warning(f"[Graph] Failed to load ML model: {e}")

        # Initialize RAG engine
        if rag_db_path and AI_AVAILABLE:
            try:
                self.rag_engine = RAGEngine(db_path=rag_db_path)
                logger.info(f"[Graph] Initialized RAG engine")
            except Exception as e:
                logger.warning(f"[Graph] Failed to initialize RAG: {e}")

        # Build graph
        self.graph = self._build_graph()

    def _build_graph(self) -> CompiledGraph:
        """Build the LangGraph workflow."""
        if not LANGGRAPH_AVAILABLE:
            logger.error("LangGraph not available")
            return None

        graph = StateGraph(JobRecommendationState)

        # Add nodes
        graph.add_node("resume_parser", resume_parser_node)
        graph.add_node("skill_extractor", skill_extractor_node)
        graph.add_node("rag_retrieval", rag_retrieval_node)
        graph.add_node(
            "ranker",
            lambda state: ranker_node(state, self.ml_pipeline)
        )
        graph.add_node("career_guidance", career_guidance_node)
        graph.add_node("email_composer", email_composer_node)
        graph.add_node("response_composer", response_composer_node)

        # Add edges
        graph.add_edge(START, "resume_parser")
        graph.add_edge("resume_parser", "skill_extractor")
        graph.add_edge("skill_extractor", "rag_retrieval")
        graph.add_edge("rag_retrieval", "ranker")
        graph.add_edge("ranker", "career_guidance")
        graph.add_edge("career_guidance", "email_composer")
        graph.add_edge("email_composer", "response_composer")
        graph.add_edge("response_composer", END)

        # Compile
        compiled = graph.compile()
        logger.info("[Graph] Workflow graph compiled")

        return compiled

    def process(self, resume_text: str, user_id: str = "anonymous", filters: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        Process resume and return job recommendations.

        Args:
            resume_text: Extracted resume text
            user_id: User identifier
            filters: Optional metadata filters

        Returns:
            Final response with recommendations and email drafts
        """
        logger.info(f"[Graph] Starting workflow for user {user_id} with filters {filters}")

        initial_state: JobRecommendationState = {
            "user_id": user_id,
            "resume_text": resume_text,
            "extracted_skills": [],
            "job_matches": [],
            "ranked_jobs": [],
            "email_drafts": [],
            "career_guidance": {},
            "final_response": {},
            "filters": filters or {},
            "errors": [],
        }

        # Execute graph
        if not self.graph:
            return {"error": "Graph not initialized"}

        try:
            final_state = self.graph.invoke(initial_state)
            logger.info(f"[Graph] Workflow completed for user {user_id}")
            return final_state.get("final_response", {})
        except Exception as e:
            logger.error(f"[Graph] Workflow error: {e}", exc_info=True)
            return {
                "error": str(e),
                "user_id": user_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }


# ─────────────────────────────────────────────────────────────────────────────
# Main / CLI
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import json

    print("\n" + "="*60)
    print("  Week 3 - LangGraph Stateful Workflow")
    print("="*60 + "\n")

    # Sample resume
    sample_resume = """
    Senior Data Engineer with 5+ years of experience in big data technologies.
    Expertise in Python, Apache Spark, Kafka, SQL, and cloud platforms (AWS, GCP).
    Proficient in ETL pipelines, real-time streaming, and data warehousing.
    Strong background in machine learning pipeline development.
    """

    graph = JobRecommendationGraph(
        ml_model_path="./ml_models/job_relevance_model",
        rag_db_path="./data/chroma_db",
    )

    result = graph.process(sample_resume, user_id="demo_user")
    print(json.dumps(result, indent=2, default=str))
