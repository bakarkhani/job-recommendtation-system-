"""
Week 2 - AI Agents Package
===========================
AI-powered components for job recommendation:
- OCR Resume Parser (3-tier: PyMuPDF → pdfplumber → EasyOCR)
- RAG Engine for semantic job matching with filter support
- Web Job Fetcher for live job listings from free APIs
- AutoGen Agents for resume analysis & skill extraction
- KaggleJobLoader for 33K real data / 5K synthetic fallback
"""

from .ocr_parser import ResumeOCRParser, ResumeExtractionError
from .rag_engine import RAGEngine
from .autogen_agents import ResumeParserAgent, SkillExtractorAgent, CareerGuidanceAgent

try:
    from .web_job_fetcher import WebJobFetcher
    _WEB_FETCHER_AVAILABLE = True
except ImportError:
    _WEB_FETCHER_AVAILABLE = False

try:
    from .kaggle_loader import KaggleJobLoader, generate_enhanced_synthetic_jobs
    _KAGGLE_LOADER_AVAILABLE = True
except ImportError:
    _KAGGLE_LOADER_AVAILABLE = False

__all__ = [
    "ResumeOCRParser",
    "ResumeExtractionError",
    "RAGEngine",
    "ResumeParserAgent",
    "SkillExtractorAgent",
    "CareerGuidanceAgent",
    "WebJobFetcher",
    "KaggleJobLoader",
    "generate_enhanced_synthetic_jobs",
]
