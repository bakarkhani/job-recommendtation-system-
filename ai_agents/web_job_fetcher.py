"""
Web Job Fetcher - Live RAG Data Source
======================================
Fetches real job listings from free APIs:
  - RemoteOK      : https://remoteok.com/api
  - Arbeitnow     : https://www.arbeitnow.com/api/job-board-api
  - Jobicy        : https://jobicy.com/api/v2/remote-jobs
  - The Muse      : https://www.themuse.com/api/public/jobs

All sources are free, no authentication required.
"""

import logging
import time
from typing import List, Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False
    logger.warning("[WebFetcher] requests not installed")


class WebJobFetcher:
    """
    Fetches live job postings from free public APIs.
    Normalises all results into a standard job dict schema:
      id, title, company, location, description, skills (list),
      work_mode, job_type, apply_url, source, fetched_at
    """

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (compatible; BDA-JobBot/1.0)",
        "Accept": "application/json",
    }
    TIMEOUT = 10  # seconds

    def __init__(self, max_per_source: int = 50):
        self.max_per_source = max_per_source

    # ── Public API ─────────────────────────────────────────────────────────

    def fetch_all(self, query: str = "data engineer") -> List[Dict[str, Any]]:
        """Fetch from all sources and return combined, deduplicated list."""
        if not REQUESTS_AVAILABLE:
            logger.error("[WebFetcher] requests library not available")
            return []

        all_jobs = []
        sources = [
            ("remoteok",  self._fetch_remoteok),
            ("arbeitnow", self._fetch_arbeitnow),
            ("jobicy",    self._fetch_jobicy),
            ("themuse",   self._fetch_themuse),
            ("remotive",  self._fetch_remotive),
            ("adzuna",    self._fetch_adzuna),
        ]

        for name, fetch_fn in sources:
            try:
                jobs = fetch_fn(query)
                logger.info(f"[WebFetcher] {name}: {len(jobs)} jobs fetched")
                all_jobs.extend(jobs)
                time.sleep(0.5)  # polite delay between requests
            except Exception as e:
                logger.warning(f"[WebFetcher] {name} failed: {e}")

        # Deduplicate by title+company
        seen = set()
        unique = []
        for job in all_jobs:
            key = (job['title'].lower(), job['company'].lower())
            if key not in seen:
                seen.add(key)
                unique.append(job)

        logger.info(f"[WebFetcher] Total unique jobs: {len(unique)}")
        return unique

    def fetch_source(self, source: str, query: str = "data engineer") -> List[Dict[str, Any]]:
        """Fetch from a single named source."""
        mapping = {
            "remoteok":  self._fetch_remoteok,
            "arbeitnow": self._fetch_arbeitnow,
            "jobicy":    self._fetch_jobicy,
            "themuse":   self._fetch_themuse,
            "remotive":  self._fetch_remotive,
            "adzuna":    self._fetch_adzuna,
        }
        fn = mapping.get(source)
        if not fn:
            raise ValueError(f"Unknown source '{source}'. Options: {list(mapping)}")
        return fn(query)

    # ── Remotive ───────────────────────────────────────────────────────────

    def _fetch_remotive(self, query: str) -> List[Dict[str, Any]]:
        """Fetch from Remotive.io public API."""
        url = f"https://remotive.com/api/remote-jobs?search={query.replace(' ', '+')}&limit={self.max_per_source}"
        resp = requests.get(url, headers=self.HEADERS, timeout=self.TIMEOUT)
        resp.raise_for_status()
        data = resp.json().get("jobs", [])

        jobs = []
        for item in data:
            title = item.get("title", "")
            desc = item.get("description", "")
            # Strip HTML
            import re
            desc_clean = re.sub(r"<[^>]+>", " ", desc)[:1000]
            
            jobs.append({
                "id": f"remotive_{item.get('id', len(jobs))}",
                "title": title,
                "company": item.get("company_name", "Unknown"),
                "location": "Remote",
                "description": desc_clean,
                "skills": list(item.get("tags", [])),
                "work_mode": "remote",
                "job_type": item.get("job_type", "full-time"),
                "salary_min": 0,
                "salary_max": 0,
                "apply_url": item.get("url", ""),
                "source": "remotive",
                "fetched_at": datetime.utcnow().isoformat(),
            })
            if len(jobs) >= self.max_per_source:
                break
        return jobs

    # ── Adzuna (Public-ish) ────────────────────────────────────────────────

    def _fetch_adzuna(self, query: str) -> List[Dict[str, Any]]:
        """
        Fetch from Adzuna (requires app_id/key in env for full use).
        Using their public demo/free tier endpoints if keys missing.
        """
        import os
        app_id = os.getenv("ADZUNA_APP_ID")
        app_key = os.getenv("ADZUNA_APP_KEY")
        
        if not app_id or not app_key:
            # Fallback to a mock or empty if keys not present, 
            # or try a search that might work for some public regions.
            return []

        url = f"https://api.adzuna.com/v1/api/jobs/gb/search/1"
        params = {
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": self.max_per_source,
            "what": query,
            "content-type": "application/json"
        }
        
        resp = requests.get(url, params=params, headers=self.HEADERS, timeout=self.TIMEOUT)
        if resp.status_code != 200:
            return []
            
        data = resp.json().get("results", [])
        jobs = []
        for item in data:
            title = item.get("title", "")
            import re
            title = re.sub(r"<[^>]+>", "", title)
            desc = re.sub(r"<[^>]+>", "", item.get("description", ""))[:1000]
            
            jobs.append({
                "id": f"adzuna_{item.get('id', len(jobs))}",
                "title": title,
                "company": item.get("company", {}).get("display_name", "Unknown"),
                "location": item.get("location", {}).get("display_name", "UK"),
                "description": desc,
                "skills": self._extract_skills_from_text(title + " " + desc),
                "work_mode": "remote" if "remote" in title.lower() or "remote" in desc.lower() else "on-site",
                "job_type": "full-time",
                "salary_min": int(item.get("salary_min", 0) or 0),
                "salary_max": int(item.get("salary_max", 0) or 0),
                "apply_url": item.get("redirect_url", ""),
                "source": "adzuna",
                "fetched_at": datetime.utcnow().isoformat(),
            })
        return jobs

    # ── RemoteOK ───────────────────────────────────────────────────────────

    def _fetch_remoteok(self, query: str) -> List[Dict[str, Any]]:
        url = "https://remoteok.com/api"
        resp = requests.get(url, headers=self.HEADERS, timeout=self.TIMEOUT)
        resp.raise_for_status()
        data = resp.json()

        jobs = []
        for item in data[1:]:  # first element is metadata
            if not isinstance(item, dict):
                continue
            title = item.get("position", "")
            # Simple query filter
            if query and query.lower() not in (title + " " + " ".join(item.get("tags", []))).lower():
                continue
            jobs.append({
                "id": f"remoteok_{item.get('id', '')}",
                "title": title,
                "company": item.get("company", "Unknown"),
                "location": "Remote",
                "description": item.get("description", "")[:1000],
                "skills": list(item.get("tags", [])),
                "work_mode": "remote",
                "job_type": "full-time",
                "salary_min": item.get("salary_min", 0) or 0,
                "salary_max": item.get("salary_max", 0) or 0,
                "apply_url": item.get("url", ""),
                "source": "remoteok",
                "fetched_at": datetime.utcnow().isoformat(),
            })
            if len(jobs) >= self.max_per_source:
                break

        return jobs

    # ── Arbeitnow ──────────────────────────────────────────────────────────

    def _fetch_arbeitnow(self, query: str) -> List[Dict[str, Any]]:
        url = "https://www.arbeitnow.com/api/job-board-api"
        resp = requests.get(url, headers=self.HEADERS, timeout=self.TIMEOUT)
        resp.raise_for_status()
        data = resp.json().get("data", [])

        jobs = []
        for item in data:
            title = item.get("title", "")
            desc  = item.get("description", "")
            if query and query.lower() not in (title + " " + desc).lower():
                continue
            skills = self._extract_skills_from_text(title + " " + desc)
            jobs.append({
                "id": f"arbeitnow_{item.get('slug', len(jobs))}",
                "title": title,
                "company": item.get("company_name", "Unknown"),
                "location": item.get("location", "Remote"),
                "description": desc[:1000],
                "skills": skills,
                "work_mode": "remote" if item.get("remote", False) else "on-site",
                "job_type": item.get("job_types", ["full-time"])[0] if item.get("job_types") else "full-time",
                "salary_min": 0,
                "salary_max": 0,
                "apply_url": item.get("url", ""),
                "source": "arbeitnow",
                "fetched_at": datetime.utcnow().isoformat(),
            })
            if len(jobs) >= self.max_per_source:
                break

        return jobs

    # ── Jobicy ─────────────────────────────────────────────────────────────

    def _fetch_jobicy(self, query: str) -> List[Dict[str, Any]]:
        url = f"https://jobicy.com/api/v2/remote-jobs?count={self.max_per_source}&tag={query.replace(' ', '+')}"
        resp = requests.get(url, headers=self.HEADERS, timeout=self.TIMEOUT)
        resp.raise_for_status()
        data = resp.json().get("jobs", [])

        jobs = []
        for item in data:
            title = item.get("jobTitle", "")
            desc  = item.get("jobExcerpt", "")
            skills = self._extract_skills_from_text(title + " " + desc)
            jobs.append({
                "id": f"jobicy_{item.get('id', len(jobs))}",
                "title": title,
                "company": item.get("companyName", "Unknown"),
                "location": item.get("jobGeo", "Remote"),
                "description": desc[:1000],
                "skills": skills,
                "work_mode": "remote",
                "job_type": item.get("jobType", "full-time"),
                "salary_min": int(item.get("annualSalaryMin", 0) or 0),
                "salary_max": int(item.get("annualSalaryMax", 0) or 0),
                "apply_url": item.get("url", ""),
                "source": "jobicy",
                "fetched_at": datetime.utcnow().isoformat(),
            })

        return jobs

    # ── The Muse ───────────────────────────────────────────────────────────

    def _fetch_themuse(self, query: str) -> List[Dict[str, Any]]:
        url = "https://www.themuse.com/api/public/jobs"
        params = {"page": 0, "descending": True, "category": "Data Science"}
        resp = requests.get(url, headers=self.HEADERS, params=params, timeout=self.TIMEOUT)
        resp.raise_for_status()
        data = resp.json().get("results", [])

        jobs = []
        for item in data:
            title = item.get("name", "")
            desc_parts = item.get("contents", "")
            # Strip basic HTML tags
            import re
            desc = re.sub(r"<[^>]+>", " ", desc_parts)[:1000]
            if query and query.lower() not in (title + " " + desc).lower():
                continue
            company = item.get("company", {}).get("name", "Unknown")
            locations = item.get("locations", [])
            location = locations[0].get("name", "Remote") if locations else "Remote"
            levels = item.get("levels", [])
            level = levels[0].get("name", "Mid Level") if levels else "Mid Level"
            skills = self._extract_skills_from_text(title + " " + desc)
            jobs.append({
                "id": f"themuse_{item.get('id', len(jobs))}",
                "title": title,
                "company": company,
                "location": location,
                "description": desc,
                "skills": skills,
                "work_mode": "remote" if "remote" in location.lower() else "on-site",
                "job_type": "full-time",
                "experience_level": level,
                "salary_min": 0,
                "salary_max": 0,
                "apply_url": item.get("refs", {}).get("landing_page", ""),
                "source": "themuse",
                "fetched_at": datetime.utcnow().isoformat(),
            })
            if len(jobs) >= self.max_per_source:
                break

        return jobs

    # ── Skill extraction helper ─────────────────────────────────────────────

    _SKILL_KEYWORDS = [
        "Python", "Java", "Scala", "Go", "Rust", "JavaScript", "TypeScript",
        "SQL", "PostgreSQL", "MySQL", "MongoDB", "Redis", "Cassandra",
        "Apache Spark", "Spark", "Hadoop", "Kafka", "Flink", "Airflow",
        "AWS", "GCP", "Azure", "Docker", "Kubernetes",
        "Machine Learning", "Deep Learning", "TensorFlow", "PyTorch",
        "Scikit-learn", "Pandas", "NumPy", "dbt", "ETL", "ELT",
        "Tableau", "Power BI", "Looker", "Grafana",
        "FastAPI", "Flask", "Django", "React", "Node.js",
        "Databricks", "Snowflake", "BigQuery", "Redshift",
        "NLP", "LLM", "LangChain", "RAG", "Vector Database",
    ]

    def _extract_skills_from_text(self, text: str) -> List[str]:
        text_lower = text.lower()
        return [s for s in self._SKILL_KEYWORDS if s.lower() in text_lower]
