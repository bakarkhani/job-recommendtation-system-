"""
Kaggle Job Loader & Enhanced Synthetic Generator
=================================================
Task 1: Loads real 33K Kaggle LinkedIn job postings, or falls back to
5,000 enhanced synthetic jobs with realistic distributions.

Usage:
    from ai_agents.kaggle_loader import KaggleJobLoader
    loader = KaggleJobLoader()
    jobs = loader.load()  # tries Kaggle CSV first, falls back to synthetic
"""

import os
import csv
import random
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')

# ── Role families with realistic salary ranges ──
ROLE_FAMILIES = {
    "data_ml": {
        "titles": ["Data Scientist", "Senior Data Scientist", "ML Engineer", "Senior ML Engineer",
                    "Data Analyst", "Machine Learning Engineer", "AI Engineer", "Data Science Manager"],
        "salary_min": 90000, "salary_max": 180000,
    },
    "backend": {
        "titles": ["Backend Developer", "Senior Backend Developer", "Software Engineer",
                    "Senior Software Engineer", "Backend Engineer", "Principal Engineer"],
        "salary_min": 95000, "salary_max": 175000,
    },
    "frontend": {
        "titles": ["Frontend Developer", "Senior Frontend Developer", "UI Engineer",
                    "React Developer", "Frontend Engineer", "Web Developer"],
        "salary_min": 80000, "salary_max": 160000,
    },
    "devops": {
        "titles": ["DevOps Engineer", "Senior DevOps Engineer", "Platform Engineer",
                    "SRE", "Cloud Engineer", "Infrastructure Engineer"],
        "salary_min": 100000, "salary_max": 185000,
    },
    "data_eng": {
        "titles": ["Data Engineer", "Senior Data Engineer", "Analytics Engineer",
                    "Big Data Engineer", "Data Architect", "Pipeline Engineer"],
        "salary_min": 95000, "salary_max": 180000,
    },
}

WORK_MODES = ["remote", "on-site", "hybrid"]
WORK_MODE_WEIGHTS = [0.35, 0.45, 0.20]

EXPERIENCE_LEVELS = ["junior", "mid", "senior", "lead"]
EXPERIENCE_WEIGHTS = [0.20, 0.50, 0.25, 0.05]

JOB_TYPES = ["full-time", "part-time", "contract"]
JOB_TYPE_WEIGHTS = [0.70, 0.15, 0.15]

COMPANIES = [
    "Google", "Microsoft", "Amazon", "Apple", "Meta", "Netflix",
    "Spotify", "Slack", "Shopify", "Stripe", "Airbnb", "Uber",
    "LinkedIn", "Twitter", "Adobe", "Salesforce", "Oracle", "IBM",
    "Intel", "Nvidia", "Databricks", "Palantir", "OpenAI", "Anthropic",
    "GitHub", "Notion", "Figma", "Canva", "Dropbox", "Tesla",
]

CITIES = [
    ("San Francisco", "US"), ("New York", "US"), ("Seattle", "US"),
    ("Austin", "US"), ("Boston", "US"), ("Chicago", "US"),
    ("London", "UK"), ("Berlin", "DE"), ("Amsterdam", "NL"),
    ("Paris", "FR"), ("Dublin", "IE"), ("Toronto", "CA"),
    ("Vancouver", "CA"), ("Sydney", "AU"), ("Bangalore", "IN"),
]

TECH_SKILLS = [
    "Python", "Java", "SQL", "Spark", "Kafka", "AWS", "GCP", "Azure",
    "Docker", "Kubernetes", "TensorFlow", "PyTorch", "Scikit-learn",
    "React", "Angular", "Node.js", "TypeScript", "JavaScript", "Go", "Rust",
    "PostgreSQL", "MongoDB", "Redis", "Airflow", "DBT", "Snowflake",
    "Git", "CI/CD", "Terraform", "Tableau", "Looker", "Hadoop",
    "FastAPI", "Flask", "Django", "GraphQL", "REST", "OpenAI",
    "LangChain", "Hugging Face", "Docker", "Kubernetes",
]

DESCRIPTION_TEMPLATES = [
    "We are looking for a talented {title} to join our {company} team. "
    "You will work on cutting-edge projects with a collaborative group of engineers. "
    "Key technologies include {skills}. {exp_required} experience required. "
    "Excellent communication and problem-solving skills are a must.",

    "{company} is hiring a {title} to help build and scale our platforms. "
    "You will design, develop, and deploy solutions using {skills}. "
    "This role requires {exp_required} experience in related technologies. "
    "We offer competitive compensation and a dynamic work environment.",

    "Join {company} as a {title} and work with a world-class engineering team. "
    "You will be responsible for architecting and implementing solutions "
    "using {skills}. {exp_required} experience preferred. "
    "If you are passionate about technology and innovation, apply today!",
]


def pick_weighted(options, weights):
    """Pick an option from a weighted distribution."""
    return random.choices(options, weights=weights, k=1)[0]


def generate_enhanced_synthetic_jobs(count: int = 5000) -> List[Dict]:
    """
    Generate count enhanced synthetic job postings with realistic
    distributions for work mode, salary, experience, location, etc.
    """
    jobs = []
    seen = set()
    today = datetime.now()

    for i in range(count):
        family_key = random.choice(list(ROLE_FAMILIES.keys()))
        family = ROLE_FAMILIES[family_key]

        title = random.choice(family["titles"])
        company = random.choice(COMPANIES)
        city, country_code = random.choice(CITIES)

        salary_min = random.randint(family["salary_min"], family["salary_max"] - 10000)
        salary_max = salary_min + random.randint(10000, 40000)

        work_mode = pick_weighted(WORK_MODES, WORK_MODE_WEIGHTS)
        experience_level = pick_weighted(EXPERIENCE_LEVELS, EXPERIENCE_WEIGHTS)
        job_type = pick_weighted(JOB_TYPES, JOB_TYPE_WEIGHTS)

        num_skills = random.randint(5, 12)
        skills = random.sample(TECH_SKILLS, num_skills)

        exp_required = {"junior": "0-2 years", "mid": "3-5 years",
                        "senior": "5-8 years", "lead": "8+ years"}[experience_level]

        description_template = random.choice(DESCRIPTION_TEMPLATES)
        description = description_template.format(
            title=title, company=company,
            skills=", ".join(skills[:5]),
            exp_required=exp_required
        )

        posted_date = (today - timedelta(days=random.randint(0, 60))).strftime("%Y-%m-%d")

        location_str = f"{city}, {country_code}" if random.random() > 0.3 else city

        job_id = i + 1

        jobs.append({
            "id": job_id,
            "title": title,
            "company": company,
            "location": location_str,
            "skills": skills,
            "salary_min": salary_min,
            "salary_max": salary_max,
            "work_mode": work_mode,
            "job_type": job_type,
            "experience_level": experience_level,
            "description": description,
            "apply_url": f"https://apply.example.com/positions/{company.lower()}-{job_id}",
            "country": country_code,
            "source": "synthetic",
            "posted_date": posted_date,
            "created_at": today.isoformat(),
        })

    logger.info(f"Generated {len(jobs)} enhanced synthetic jobs")
    return jobs


def _parse_skills(skills_str: str) -> List[str]:
    """Parse a skills string into a list, handling various delimiters."""
    if not skills_str:
        return []
    for delim in ["|", ",", ";"]:
        if delim in skills_str:
            return [s.strip() for s in skills_str.split(delim) if s.strip()]
    return [skills_str.strip()]


def _infer_work_mode(location: str, title: str) -> str:
    """Infer work mode from location and title text."""
    loc_lower = (location or "").lower()
    title_lower = (title or "").lower()
    if "remote" in loc_lower or "remote" in title_lower:
        return "remote"
    if "hybrid" in loc_lower or "hybrid" in title_lower:
        return "hybrid"
    return "on-site"


def _infer_experience(title: str) -> str:
    """Infer experience level from job title."""
    title_lower = (title or "").lower()
    if any(w in title_lower for w in ["senior", "lead", "principal", "staff", "sr"]):
        return "senior"
    if any(w in title_lower for w in ["junior", "entry", "jr", "graduate"]):
        return "junior"
    if any(w in title_lower for w in ["intern"]):
        return "junior"
    return "mid"


def _extract_country(location: str) -> str:
    """Extract country code from a location string."""
    if not location:
        return ""
    parts = location.replace(",", " ").split()
    country_map = {
        "usa": "US", "us": "US", "united states": "US", "america": "US",
        "uk": "UK", "united kingdom": "UK", "england": "UK", "london": "UK",
        "canada": "CA", "can": "CA", "toronto": "CA",
        "germany": "DE", "de": "DE", "berlin": "DE",
        "france": "FR", "fr": "FR", "paris": "FR",
        "netherlands": "NL", "nl": "NL", "amsterdam": "NL",
        "australia": "AU", "au": "AU", "sydney": "AU",
        "india": "IN", "in": "IN", "bangalore": "IN",
        "singapore": "SG", "sg": "SG",
        "ireland": "IE", "ie": "IE", "dublin": "IE",
    }
    for part in reversed(parts):
        clean = part.strip(".,;:()").lower()
        if clean in country_map:
            return country_map[clean]
    return ""


class KaggleJobLoader:
    """
    Loads jobs from Kaggle CSV datasets with fallback to enhanced synthetic data.

    Tries these paths in order:
      1. data/jobs_dataset_kaggle.csv
      2. data/linkedin_jobs.csv
      3. data/postings.csv
    If none exist, generates 5,000 enhanced synthetic jobs.
    """

    KAGGLE_PATHS = [
        os.path.join(DATA_DIR, "jobs_dataset_kaggle.csv"),
        os.path.join(DATA_DIR, "linkedin_jobs.csv"),
        os.path.join(DATA_DIR, "postings.csv"),
    ]

    KAGGLE_COLUMN_MAP = {
        "job_id": "id",
        "title": "title",
        "company_name": "company",
        "location": "location",
        "job_skills": "skills",
        "min_salary": "salary_min",
        "max_salary": "salary_max",
        "description": "description",
        "apply_url": "apply_url",
        "post_date": "posted_date",
        "work_type": "work_mode",
        "job_type": "job_type",
        "experience": "experience_level",
        "country": "country",
        "company": "company",
    }

    def __init__(self, fallback_count: int = 5000):
        self.fallback_count = fallback_count

    def load(self) -> List[Dict]:
        """Try Kaggle paths first; fall back to enhanced synthetic on failure."""
        for path in self.KAGGLE_PATHS:
            if os.path.exists(path):
                logger.info(f"[KaggleLoader] Found Kaggle CSV: {path}")
                try:
                    return self._parse_kaggle(path)
                except Exception as e:
                    logger.warning(f"[KaggleLoader] Failed to parse {path}: {e}")
                    continue

        logger.info(f"[KaggleLoader] No Kaggle CSV found. Generating {self.fallback_count} enhanced synthetic jobs.")
        return generate_enhanced_synthetic_jobs(self.fallback_count)

    def _parse_kaggle(self, path: str) -> List[Dict]:
        """Parse a Kaggle CSV and normalize to internal schema."""
        import pandas as pd
        df = pd.read_csv(path, nrows=None)
        jobs = []

        for _, row in df.iterrows():
            try:
                job = self._normalize_row(row)
                if job and job.get("title"):
                    jobs.append(job)
            except Exception as e:
                logger.debug(f"[KaggleLoader] Skipping malformed row: {e}")
                continue

        logger.info(f"[KaggleLoader] Loaded {len(jobs)} jobs from {path}")
        return jobs

    def _normalize_row(self, row) -> Optional[Dict]:
        """Normalize a single Kaggle row to internal schema."""
        row_dict = row.to_dict() if hasattr(row, 'to_dict') else dict(row)

        title = row_dict.get("title") or row_dict.get("job_title", "")
        if not title:
            return None

        skills_raw = row_dict.get("job_skills", row_dict.get("skills", ""))
        skills = _parse_skills(str(skills_raw)) if skills_raw else []

        location = row_dict.get("location", "")
        title_str = str(title)

        salary_min = row_dict.get("min_salary") or row_dict.get("salary_min", 0)
        salary_max = row_dict.get("max_salary") or row_dict.get("salary_max", 0)

        work_mode = row_dict.get("work_type") or row_dict.get("work_mode", "")
        if not work_mode:
            work_mode = _infer_work_mode(location, title_str)

        experience = row_dict.get("experience") or row_dict.get("experience_level", "")
        if not experience:
            experience = _infer_experience(title_str)

        country = row_dict.get("country", "")
        if not country:
            country = _extract_country(location)

        apply_url = row_dict.get("apply_url", "")
        description = row_dict.get("description", "")

        posted_date = row_dict.get("post_date", row_dict.get("posted_date", ""))
        if pd.isna(posted_date) or not posted_date:
            posted_date = datetime.now().isoformat()

        company = row_dict.get("company_name") or row_dict.get("company", "")
        job_type = row_dict.get("job_type", "full-time")

        try:
            salary_min = int(float(salary_min)) if salary_min and salary_min != 0 else 0
        except (ValueError, TypeError):
            salary_min = 0
        try:
            salary_max = int(float(salary_max)) if salary_max and salary_max != 0 else 0
        except (ValueError, TypeError):
            salary_max = 0

        return {
            "id": row_dict.get("job_id", row_dict.get("id", 0)),
            "title": title,
            "company": company,
            "location": location,
            "skills": skills,
            "salary_min": salary_min,
            "salary_max": salary_max,
            "work_mode": work_mode,
            "job_type": job_type,
            "experience_level": experience,
            "description": description,
            "apply_url": apply_url,
            "country": country,
            "source": "kaggle",
            "posted_date": str(posted_date),
            "created_at": datetime.now().isoformat(),
        }
