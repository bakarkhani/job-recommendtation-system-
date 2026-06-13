"""
Week 2 - AutoGen Multi-Agent Workflow
======================================
Implements AI agents using Microsoft's AutoGen for:
- Resume parsing and text extraction
- Skill identification and categorization
- Career guidance suggestions
- Email draft composition

Usage:
  parser_agent = ResumeParserAgent(model="gpt-3.5-turbo", api_key=key)
  resume_data = parser_agent.parse(resume_text)
  
  skills_agent = SkillExtractorAgent(model="gpt-3.5-turbo", api_key=key)
  skills = skills_agent.extract(resume_text)
"""

import os
import json
import logging
from typing import List, Dict, Optional, Any

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Try importing AutoGen
try:
    import autogen
    AUTOGEN_AVAILABLE = True
except ImportError:
    AUTOGEN_AVAILABLE = False
    logger.warning("pyautogen not installed. Install with: pip install pyautogen")

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
# AutoGen Agent Base Class
# ─────────────────────────────────────────────────────────────────────────────

class AutoGenAgent:
    """
    Base class for AutoGen-powered agents.
    Handles LLM communication and structured responses.
    """

    def __init__(
        self,
        name: str,
        role: str,
        model: str = "gpt-3.5-turbo",
        api_key: Optional[str] = None,
        temperature: float = 0.3,
    ):
        """
        Initialize an AutoGen agent.

        Args:
            name: Agent name
            role: Agent role/description
            model: LLM model (default: gpt-3.5-turbo)
            api_key: OpenAI API key (uses OPENAI_API_KEY env var if not provided)
            temperature: LLM temperature for response creativity
        """
        self.name = name
        self.role = role
        self.model = model
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.temperature = temperature

        if not self.api_key:
            raise ValueError("OpenAI API key not provided and OPENAI_API_KEY not set")

        if not OPENAI_AVAILABLE:
            raise RuntimeError("OpenAI not installed. Install with: pip install openai")

        self.client = OpenAI(api_key=self.api_key)
        logger.info(f"[AutoGen] {self.name} agent initialized with model {self.model}")

    def query_llm(
        self,
        prompt: str,
        system_role: Optional[str] = None,
        json_mode: bool = False,
    ) -> str:
        """
        Query the LLM with a prompt.

        Args:
            prompt: User prompt
            system_role: System role message
            json_mode: If True, request JSON response

        Returns:
            LLM response text
        """
        messages = []
        
        if system_role:
            messages.append({"role": "system", "content": system_role})
        
        messages.append({"role": "user", "content": prompt})

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=2000,
            )

            return response.choices[0].message.content

        except Exception as e:
            logger.error(f"[AutoGen] LLM query failed: {e}")
            return ""

    def parse_json_response(self, text: str) -> Dict[str, Any]:
        """
        Parse JSON from LLM response (handles markdown code blocks).

        Args:
            text: LLM response text

        Returns:
            Parsed JSON dict
        """
        # Try to extract JSON from markdown code blocks
        if "```json" in text:
            start = text.find("```json") + 7
            end = text.find("```", start)
            if end > start:
                text = text[start:end].strip()
        elif "```" in text:
            start = text.find("```") + 3
            end = text.find("```", start)
            if end > start:
                text = text[start:end].strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            logger.error(f"[AutoGen] JSON parse failed: {e}")
            return {}


# ─────────────────────────────────────────────────────────────────────────────
# Resume Parser Agent
# ─────────────────────────────────────────────────────────────────────────────

class ResumeParserAgent(AutoGenAgent):
    """
    Agent for parsing and structuring resume content.
    Extracts name, email, phone, work experience, education, etc.
    """

    def __init__(self, model: str = "gpt-3.5-turbo", api_key: Optional[str] = None):
        """Initialize Resume Parser Agent."""
        super().__init__(
            name="ResumeParser",
            role="Extract and structure resume information",
            model=model,
            api_key=api_key,
            temperature=0.2,
        )

    def parse(self, resume_text: str) -> Dict[str, Any]:
        """
        Parse resume text and extract structured information.

        Args:
            resume_text: Raw resume text

        Returns:
            Structured resume data
        """
        system_role = """You are an expert resume parser. Extract key information from the resume.
        Return valid JSON with: name, email, phone, location, summary, experiences (list), education (list), skills (list).
        Be concise and extract facts exactly as written in the resume."""

        prompt = f"""Parse this resume and extract key information as JSON:

        RESUME:
        {resume_text[:2000]}

        Return ONLY valid JSON (no markdown, no explanations)."""

        response = self.query_llm(prompt, system_role=system_role)
        parsed = self.parse_json_response(response)

        logger.info(f"[ResumeParser] Parsed resume for {parsed.get('name', 'unknown')}")
        return parsed

    def extract_work_experience(self, resume_text: str) -> List[Dict[str, str]]:
        """
        Extract work experience from resume.

        Args:
            resume_text: Resume text

        Returns:
            List of work experiences
        """
        prompt = f"""Extract work experience from this resume. Return JSON array with: title, company, duration, achievements.
        
        RESUME:
        {resume_text}
        
        Return ONLY JSON array."""

        response = self.query_llm(prompt)
        
        try:
            # Extract array from response
            if "[" in response:
                start = response.find("[")
                end = response.rfind("]") + 1
                json_str = response[start:end]
                return json.loads(json_str)
        except Exception as e:
            logger.error(f"[ResumeParser] Work experience parsing failed: {e}")

        return []

    def extract_education(self, resume_text: str) -> List[Dict[str, str]]:
        """
        Extract education from resume.

        Args:
            resume_text: Resume text

        Returns:
            List of education records
        """
        prompt = f"""Extract education information. Return JSON array with: degree, field, institution, graduation_year.
        
        RESUME:
        {resume_text}
        
        Return ONLY JSON array."""

        response = self.query_llm(prompt)

        try:
            if "[" in response:
                start = response.find("[")
                end = response.rfind("]") + 1
                json_str = response[start:end]
                return json.loads(json_str)
        except Exception as e:
            logger.error(f"[ResumeParser] Education parsing failed: {e}")

        return []


# ─────────────────────────────────────────────────────────────────────────────
# Skill Extractor Agent
# ─────────────────────────────────────────────────────────────────────────────

class SkillExtractorAgent(AutoGenAgent):
    """
    Agent for identifying and categorizing skills from resume text.
    Categorizes into: technical, soft, domain-specific, tools, etc.
    """

    def __init__(self, model: str = "gpt-3.5-turbo", api_key: Optional[str] = None):
        """Initialize Skill Extractor Agent."""
        super().__init__(
            name="SkillExtractor",
            role="Extract and categorize resume skills",
            model=model,
            api_key=api_key,
            temperature=0.2,
        )

    def extract(self, resume_text: str) -> Dict[str, Any]:
        """
        Extract and categorize skills from resume.

        Args:
            resume_text: Resume text

        Returns:
            Categorized skills
        """
        system_role = """You are an expert skill extraction specialist. Analyze the resume and categorize all skills.
        Return JSON with categories: technical, soft, tools, languages, certifications, domains.
        Each category contains a list of specific skills.
        Be comprehensive and accurate."""

        prompt = f"""Extract all skills from this resume and categorize them:
        
        RESUME:
        {resume_text[:2000]}

        Return ONLY valid JSON (no markdown, no explanation)."""

        response = self.query_llm(prompt, system_role=system_role)
        skills = self.parse_json_response(response)

        total_skills = sum(len(v) if isinstance(v, list) else 0 for v in skills.values())
        logger.info(f"[SkillExtractor] Extracted {total_skills} skills across categories")

        return skills

    def identify_skill_gaps(
        self,
        resume_text: str,
        job_requirements: str,
    ) -> Dict[str, Any]:
        """
        Identify skill gaps between resume and job requirements.

        Args:
            resume_text: Resume text
            job_requirements: Job description/requirements

        Returns:
            Skill gaps and learning recommendations
        """
        system_role = """You are a career coach analyzing skill gaps.
        Return JSON with: missing_skills, required_for_role, learning_priority, and suggested_resources.
        Be practical and actionable."""

        prompt = f"""Analyze skill gaps between this resume and job requirements:
        
        RESUME:
        {resume_text[:1500]}
        
        JOB REQUIREMENTS:
        {job_requirements[:1000]}
        
        Return ONLY valid JSON with gap analysis."""

        response = self.query_llm(prompt, system_role=system_role)
        gaps = self.parse_json_response(response)

        logger.info("[SkillExtractor] Identified skill gaps and recommendations")
        return gaps

    def match_skills_to_jobs(
        self,
        resume_skills: List[str],
        job_skills: List[str],
    ) -> Dict[str, Any]:
        """
        Calculate skill match percentage and identify overlaps.

        Args:
            resume_skills: Skills from resume
            job_skills: Required skills for job

        Returns:
            Match analysis
        """
        prompt = f"""Analyze skill match between resume and job:
        
        RESUME SKILLS: {', '.join(resume_skills[:10])}
        JOB SKILLS: {', '.join(job_skills[:10])}
        
        Return JSON with: match_percentage, matched_skills, missing_skills, bonus_skills."""

        response = self.query_llm(prompt)
        match = self.parse_json_response(response)

        logger.info("[SkillExtractor] Calculated skill match")
        return match


# ─────────────────────────────────────────────────────────────────────────────
# Career Guidance Agent
# ─────────────────────────────────────────────────────────────────────────────

class CareerGuidanceAgent(AutoGenAgent):
    """
    Agent for providing career guidance, recommendations, and development plans.
    """

    def __init__(self, model: str = "gpt-3.5-turbo", api_key: Optional[str] = None):
        """Initialize Career Guidance Agent."""
        super().__init__(
            name="CareerGuidance",
            role="Provide career guidance and development recommendations",
            model=model,
            api_key=api_key,
            temperature=0.4,
        )

    def generate_development_plan(
        self,
        resume_text: str,
        career_goal: str,
        timeframe_months: int = 6,
    ) -> Dict[str, Any]:
        """
        Generate a personalized career development plan.

        Args:
            resume_text: Resume text
            career_goal: User's career goal
            timeframe_months: Planning timeframe

        Returns:
            Development plan with milestones and actions
        """
        system_role = """You are a senior career coach. Create a detailed development plan.
        Return JSON with: current_level, target_role, milestones (with timeline), recommended_actions, resources."""

        prompt = f"""Create a {timeframe_months}-month career development plan:
        
        CURRENT RESUME:
        {resume_text[:1500]}
        
        CAREER GOAL: {career_goal}
        
        Return ONLY valid JSON with actionable development plan."""

        response = self.query_llm(prompt, system_role=system_role)
        plan = self.parse_json_response(response)

        logger.info("[CareerGuidance] Generated development plan")
        return plan

    def recommend_next_roles(
        self,
        resume_text: str,
        industry: Optional[str] = None,
    ) -> List[Dict[str, str]]:
        """
        Recommend next career moves based on experience.

        Args:
            resume_text: Resume text
            industry: Optional industry focus

        Returns:
            List of recommended next roles
        """
        industry_hint = f"Focus on {industry} industry." if industry else ""
        
        prompt = f"""Based on this resume, recommend 5 potential next career moves. {industry_hint}
        
        RESUME:
        {resume_text[:1500]}
        
        Return JSON array with: role_title, why_suitable, required_skills, growth_potential."""

        response = self.query_llm(prompt)
        
        try:
            if "[" in response:
                start = response.find("[")
                end = response.rfind("]") + 1
                json_str = response[start:end]
                recommendations = json.loads(json_str)
                logger.info(f"[CareerGuidance] Generated {len(recommendations)} role recommendations")
                return recommendations
        except Exception as e:
            logger.error(f"[CareerGuidance] Recommendation parsing failed: {e}")

        return []


# ─────────────────────────────────────────────────────────────────────────────
# Email Composer Agent
# ─────────────────────────────────────────────────────────────────────────────

class EmailComposerAgent(AutoGenAgent):
    """
    Agent for drafting professional job application emails.
    """

    def __init__(self, model: str = "gpt-3.5-turbo", api_key: Optional[str] = None):
        """Initialize Email Composer Agent."""
        super().__init__(
            name="EmailComposer",
            role="Draft professional job application emails",
            model=model,
            api_key=api_key,
            temperature=0.5,
        )

    def draft_application_email(
        self,
        candidate_name: str,
        candidate_email: str,
        job_title: str,
        company_name: str,
        resume_text: str,
        job_description: str,
    ) -> Dict[str, str]:
        """
        Draft a personalized job application email.

        Args:
            candidate_name: Candidate's name
            candidate_email: Candidate's email
            job_title: Job title
            company_name: Company name
            resume_text: Resume text for context
            job_description: Job posting description

        Returns:
            Email with subject and body
        """
        system_role = """You are a professional email writer. Draft a compelling, personalized job application email.
        Return JSON with: subject_line, email_body (keep it professional and concise, max 200 words).
        Make it personal and reference specific qualifications and company details."""

        prompt = f"""Draft a job application email for:
        
        CANDIDATE: {candidate_name} ({candidate_email})
        JOB: {job_title} at {company_name}
        
        KEY QUALIFICATIONS FROM RESUME:
        {resume_text[:800]}
        
        JOB DESCRIPTION:
        {job_description[:600]}
        
        Return ONLY valid JSON with subject_line and email_body."""

        response = self.query_llm(prompt, system_role=system_role)
        email = self.parse_json_response(response)

        logger.info(f"[EmailComposer] Drafted email for {job_title} at {company_name}")
        return email
