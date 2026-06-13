"""
Week 2 - OCR Resume Parser (Production Ready)
==============================================
Extracts text from resume PDFs/images using a 3-tier fallback strategy:

  Tier 1: PyMuPDF (fitz)   — fast, native text layer extraction
  Tier 2: pdfplumber        — layout-aware text extraction
  Tier 3: EasyOCR           — deep-learning OCR for scanned / image-only PDFs

Supports:
- PDF files (text-layer or scanned)
- Image files (JPEG, PNG, BMP, GIF)
- GPU-optional processing (EasyOCR tier only)

Usage:
  parser = ResumeOCRParser()
  text = parser.extract_text("path/to/resume.pdf")
  skills = parser.extract_skills(text)
"""

import os
import logging
import re
from typing import List, Optional, Union
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ─── Tier-1: PyMuPDF (fitz) ──────────────────────────────────────────────────
try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False
    logger.warning("[OCR] PyMuPDF not installed. Install with: pip install pymupdf")

# ─── Tier-2: pdfplumber ──────────────────────────────────────────────────────
try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False
    logger.warning("[OCR] pdfplumber not installed. Install with: pip install pdfplumber")

# ─── Tier-3: EasyOCR ─────────────────────────────────────────────────────────
try:
    import easyocr
    EASYOCR_AVAILABLE = True
except ImportError:
    EASYOCR_AVAILABLE = False
    logger.warning("[OCR] EasyOCR not installed. Install with: pip install easyocr")

# ─── PIL (needed for Tier-3 image conversion) ────────────────────────────────
try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# ─────────────────────────────────────────────────────────────────────────────
# Technical & Soft Skills Dictionary
# ─────────────────────────────────────────────────────────────────────────────

TECHNICAL_SKILLS = {
    # Languages
    "Python", "Java", "C++", "C#", "JavaScript", "TypeScript", "Go", "Rust",
    "PHP", "Ruby", "Kotlin", "Swift", "R", "Scala", "Julia", "MATLAB",
    # Big Data & Streaming
    "Apache Spark", "Spark", "Hadoop", "Kafka", "Flink", "Storm", "Hive",
    "Presto", "Druid", "Databricks",
    # Databases
    "SQL", "PostgreSQL", "MySQL", "MongoDB", "Redis", "Cassandra", "DynamoDB",
    "Elasticsearch", "Neo4j", "CouchDB", "Oracle",
    # Cloud Platforms
    "AWS", "Azure", "Google Cloud", "GCP", "Databricks", "Snowflake",
    # DevOps & Containers
    "Docker", "Kubernetes", "CI/CD", "Jenkins", "GitLab", "GitHub Actions",
    "Terraform", "CloudFormation", "Ansible",
    # ML & AI
    "Machine Learning", "Deep Learning", "TensorFlow", "PyTorch", "Scikit-learn",
    "Keras", "XGBoost", "NLP", "Computer Vision", "LLM", "LangChain",
    # Data Tools
    "Tableau", "Power BI", "Looker", "Grafana", "Airflow", "dbt", "ELT", "ETL",
    "Great Expectations", "Pandas", "NumPy", "Plotly", "Matplotlib",
    # Web Frameworks
    "Flask", "Django", "FastAPI", "React", "Vue", "Angular", "Node.js",
    "Express", "Spring Boot", "ASP.NET",
}

SOFT_SKILLS = {
    "Communication", "Leadership", "Team Collaboration", "Problem Solving",
    "Analytical Thinking", "Project Management", "Agile", "Scrum",
    "Mentoring", "Documentation", "Critical Thinking", "Time Management",
}

ALL_SKILLS = TECHNICAL_SKILLS | SOFT_SKILLS


# ─────────────────────────────────────────────────────────────────────────────
# ResumeOCRParser
# ─────────────────────────────────────────────────────────────────────────────

class ResumeExtractionError(Exception):
    """Exception raised when all resume text extraction strategies fail."""
    pass


class ResumeOCRParser:
    """
    Extract text from resume PDFs/images using a 3-tier fallback strategy.

    Tier 1 — PyMuPDF   : Fastest; extracts the native text layer of digital PDFs.
    Tier 2 — pdfplumber: Layout-aware extraction; good for column/table resumes.
    Tier 3 — EasyOCR   : Deep-learning OCR; handles scanned/image-only PDFs.

    No Tesseract or Poppler binaries required.
    """

    def __init__(self, gpu: bool = False, min_text_length: int = 50):
        """
        Args:
            gpu: Enable GPU for EasyOCR tier (requires CUDA). Default: False.
            min_text_length: Minimum char count before we consider a tier "successful".
        """
        self.gpu = gpu
        self.min_text_length = min_text_length
        self._easyocr_reader = None  # lazy init — slow to load

        # Log availability summary once
        tiers = []
        if PYMUPDF_AVAILABLE:   tiers.append("Tier-1=PyMuPDF")
        if PDFPLUMBER_AVAILABLE: tiers.append("Tier-2=pdfplumber")
        if EASYOCR_AVAILABLE:   tiers.append("Tier-3=EasyOCR")
        logger.info(f"[OCR] Parser ready. Available tiers: {', '.join(tiers) or 'NONE'}")

    # ── Public API ────────────────────────────────────────────────────────────

    def extract_text(self, file_path: Union[str, Path]) -> str:
        """
        Extract text from a resume PDF or image, using the best available tier.

        Returns:
            Extracted text string (may be empty if all tiers fail).
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"Resume file not found: {file_path}")

        ext = file_path.suffix.lower()
        if ext == ".pdf":
            return self._extract_from_pdf(file_path)
        elif ext in {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tiff", ".webp"}:
            return self._extract_from_image(file_path)
        else:
            raise ValueError(f"Unsupported file type: {file_path.suffix}")

    def extract_skills(self, text: str) -> List[str]:
        """Extract technical and soft skills from resume text."""
        text_lower = text.lower()
        found = {skill for skill in ALL_SKILLS if skill.lower() in text_lower}
        logger.info(f"[OCR] Found {len(found)} skills")
        return sorted(found)

    def extract_email(self, text: str) -> Optional[str]:
        """Extract first email address found in text."""
        pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        matches = re.findall(pattern, text)
        if matches:
            logger.info(f"[OCR] Found email: {matches[0]}")
            return matches[0]
        return None

    def extract_phone(self, text: str) -> Optional[str]:
        """Extract first phone number found in text."""
        pattern = r'[\+]?[(]?[0-9]{3}[)]?[-\s\.]?[0-9]{3}[-\s\.]?[0-9]{4,6}'
        matches = re.findall(pattern, text)
        if matches:
            logger.info(f"[OCR] Found phone: {matches[0]}")
            return matches[0]
        return None

    # ── Private: PDF extraction ───────────────────────────────────────────────

    def _extract_from_pdf(self, pdf_path: Path) -> str:
        """Try each tier in order; return first result with enough text."""
        logger.info(f"[OCR] Extracting text from PDF: {pdf_path.name}")

        # ── Tier 1: PyMuPDF ──────────────────────────────────────────────────
        if PYMUPDF_AVAILABLE:
            try:
                text = self._tier1_pymupdf(pdf_path)
                if len(text.strip()) >= self.min_text_length:
                    logger.info(f"[OCR] Tier-1 (PyMuPDF) succeeded: {len(text)} chars")
                    return text
                logger.info(f"[OCR] Tier-1 yielded {len(text.strip())} chars — falling through")
            except Exception as e:
                logger.warning(f"[OCR] Tier-1 failed: {e}")
        else:
            logger.info("[OCR] Tier-1 unavailable (PyMuPDF not installed)")

        # ── Tier 2: pdfplumber ───────────────────────────────────────────────
        if PDFPLUMBER_AVAILABLE:
            try:
                text = self._tier2_pdfplumber(pdf_path)
                if len(text.strip()) >= self.min_text_length:
                    logger.info(f"[OCR] Tier-2 (pdfplumber) succeeded: {len(text)} chars")
                    return text
                logger.info(f"[OCR] Tier-2 yielded {len(text.strip())} chars — falling through")
            except Exception as e:
                logger.warning(f"[OCR] Tier-2 failed: {e}")
        else:
            logger.info("[OCR] Tier-2 unavailable (pdfplumber not installed)")

        # ── Tier 3: EasyOCR (render PDF pages as images) ─────────────────────
        if EASYOCR_AVAILABLE and PYMUPDF_AVAILABLE:
            try:
                text = self._tier3_easyocr_pdf(pdf_path)
                if text.strip():
                    logger.info(f"[OCR] Tier-3 (EasyOCR) succeeded: {len(text)} chars")
                    return text
            except Exception as e:
                logger.warning(f"[OCR] Tier-3 failed: {e}")
        else:
            logger.info("[OCR] Tier-3 unavailable (EasyOCR or PyMuPDF not installed)")

        logger.error(f"[OCR] All tiers failed for: {pdf_path.name}")
        raise ResumeExtractionError(
            f"All extraction strategies (PyMuPDF, pdfplumber, and EasyOCR) failed to extract readable text from PDF: {pdf_path.name}. "
            "The file might be scanned, corrupt, or password-protected."
        )

    def _tier1_pymupdf(self, pdf_path: Path) -> str:
        """PyMuPDF native text-layer extraction."""
        texts = []
        with fitz.open(str(pdf_path)) as doc:
            for i, page in enumerate(doc):
                page_text = page.get_text("text")
                if page_text.strip():
                    texts.append(page_text)
                logger.debug(f"[OCR/T1] Page {i+1}: {len(page_text)} chars")
        return "\n".join(texts)

    def _tier2_pdfplumber(self, pdf_path: Path) -> str:
        """pdfplumber layout-aware text extraction."""
        texts = []
        with pdfplumber.open(str(pdf_path)) as pdf:
            for i, page in enumerate(pdf.pages):
                page_text = page.extract_text() or ""
                if page_text.strip():
                    texts.append(page_text)
                logger.debug(f"[OCR/T2] Page {i+1}: {len(page_text)} chars")
        return "\n".join(texts)

    def _tier3_easyocr_pdf(self, pdf_path: Path) -> str:
        """EasyOCR on PDF pages rendered as images via PyMuPDF."""
        import numpy as np
        reader = self._get_easyocr_reader()
        texts = []

        with fitz.open(str(pdf_path)) as doc:
            for i, page in enumerate(doc):
                # Render at 2× zoom for better OCR accuracy
                mat = fitz.Matrix(2.0, 2.0)
                pix = page.get_pixmap(matrix=mat, alpha=False)
                img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                    pix.height, pix.width, pix.n
                )
                results = reader.readtext(img_array, detail=0)
                page_text = "\n".join(results)
                if page_text.strip():
                    texts.append(page_text)
                logger.info(f"[OCR/T3] Page {i+1}: {len(page_text)} chars")

        return "\n".join(texts)

    # ── Private: Image extraction ─────────────────────────────────────────────

    def _extract_from_image(self, image_path: Path) -> str:
        """Extract text from an image file using EasyOCR."""
        logger.info(f"[OCR] Extracting text from image: {image_path.name}")

        if not EASYOCR_AVAILABLE:
            raise ResumeExtractionError(
                "EasyOCR is not available. Please install easyocr (pip install easyocr) to parse image resumes."
            )

        try:
            reader = self._get_easyocr_reader()
            results = reader.readtext(str(image_path), detail=0)
            text = "\n".join(results)
            logger.info(f"[OCR] Extracted {len(text)} chars from image")
            if not text.strip():
                raise ResumeExtractionError("No text was detected in the image.")
            return text
        except Exception as e:
            logger.error(f"[OCR] Image extraction failed: {e}")
            raise ResumeExtractionError(f"Failed to extract text from image {image_path.name}: {str(e)}")

    # ── Private: EasyOCR lazy init ────────────────────────────────────────────

    def _get_easyocr_reader(self):
        """Lazily initialise EasyOCR reader (slow first-time load)."""
        if self._easyocr_reader is None:
            logger.info(f"[OCR] Initialising EasyOCR reader (gpu={self.gpu})…")
            self._easyocr_reader = easyocr.Reader(['en'], gpu=self.gpu, verbose=False)
            logger.info("[OCR] EasyOCR reader ready")
        return self._easyocr_reader
