"""
Week 2 - RAG Engine for Semantic Job Matching (Upgraded)
=========================================================
Implements Retrieval-Augmented Generation (RAG) pipeline using:
- ChromaDB for vector storage
- Sentence Transformers for embeddings
- Optional OpenAI LLM for semantic enhancements
- Filter support: work_mode, country, job_type, experience_level

Usage:
  rag = RAGEngine(db_path="./data/chroma_db")
  rag.add_jobs(jobs_list)
  matches = rag.retrieve_matches(resume_skills, top_k=10, filters={"work_mode": "remote"})
"""

import os
import logging
import re
from typing import List, Dict, Optional, Any

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── TF-IDF fallback ───────────────────────────────────────────────────────────
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    import numpy as np
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False
    TfidfVectorizer = None
    cosine_similarity = None
    np = None
    logger.warning("[RAG] sklearn not available for TF-IDF fallback")

# ── ChromaDB ──────────────────────────────────────────────────────────────────
try:
    import chromadb
    CHROMADB_AVAILABLE = True
except ImportError:
    CHROMADB_AVAILABLE = False
    logger.warning("[RAG] chromadb not installed. Install with: pip install chromadb")

# ── Sentence Transformers ─────────────────────────────────────────────────────
try:
    from sentence_transformers import SentenceTransformer
    SBERT_AVAILABLE = True
except ImportError:
    SBERT_AVAILABLE = False
    logger.warning("[RAG] sentence-transformers not installed.")

# ── OpenAI (optional) ─────────────────────────────────────────────────────────
try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
# RAG Engine
# ─────────────────────────────────────────────────────────────────────────────

class RAGEngine:
    """
    Retrieval-Augmented Generation engine for semantic job matching.

    - Stores job embeddings in ChromaDB
    - Retrieves semantically similar jobs to resume skills
    - Supports metadata filtering (work_mode, country, job_type, experience_level)
    - Optionally uses LLM for enhanced recommendations
    """

    def __init__(
        self,
        db_path: str = "./data/chroma_db",
        model_name: str = "all-MiniLM-L6-v2",
        collection_name: str = "jobs",
        openai_key: Optional[str] = None,
    ):
        self.db_path = db_path
        self.model_name = model_name
        self.collection_name = collection_name
        self.openai_key = openai_key or os.getenv("OPENAI_API_KEY")

        if not CHROMADB_AVAILABLE:
            raise RuntimeError("chromadb not available. Install with: pip install chromadb")

        os.makedirs(db_path, exist_ok=True)

        # ── ChromaDB client (new API, no deprecated Settings) ─────────────────
        try:
            self.client = chromadb.PersistentClient(path=db_path)
        except Exception:
            # Fall back to in-memory if persistent fails
            self.client = chromadb.Client()

        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(f"[RAG] ChromaDB initialized at {db_path}")

        # ── Embedding model (with TF-IDF fallback) ────────────────────────────
        self.use_tfidf = False
        self.tfidf_vectorizer = None
        self._corpus_embeddings = None
        self._corpus_texts = []
        self._corpus_ids = []
        self._corpus_metadatas = []

        if SBERT_AVAILABLE:
            try:
                import os as _os
                if _os.getenv("RAG_USE_SBERT", "0").lower() in ("1", "true", "yes"):
                    self.embedder = SentenceTransformer(model_name)
                    logger.info(f"[RAG] Loaded embedding model: {model_name}")
                else:
                    raise RuntimeError("RAG_USE_SBERT not set, using TF-IDF for speed")
            except Exception as e:
                logger.warning(f"[RAG] SentenceTransformer skipped ({e}), using TF-IDF fallback")
                self.embedder = None
                self.use_tfidf = True
        else:
            self.embedder = None
            self.use_tfidf = True
            logger.warning("[RAG] SentenceTransformer not available, using TF-IDF fallback")

        if self.use_tfidf:
            if SKLEARN_AVAILABLE:
                try:
                    self.tfidf_vectorizer = TfidfVectorizer(max_features=5000, stop_words='english')
                    logger.info("[RAG] TF-IDF fallback vectorizer initialized")
                except Exception as e:
                    logger.error(f"[RAG] TF-IDF fallback also failed: {e}")
                    self.embedder = None
                    self.use_tfidf = False
            else:
                logger.error("[RAG] sklearn not available for TF-IDF fallback")
                self.embedder = None
                self.use_tfidf = False

        # ── OpenAI (optional) ─────────────────────────────────────────────────
        if self.openai_key and OPENAI_AVAILABLE:
            self.llm_client = OpenAI(api_key=self.openai_key)
            logger.info("[RAG] OpenAI client initialised")
        else:
            self.llm_client = None

    # ── Indexing ──────────────────────────────────────────────────────────────

    def add_jobs(self, jobs: List[Dict[str, Any]]) -> int:
        """
        Index jobs into ChromaDB for semantic search.

        Args:
            jobs: List of job dicts.

        Returns:
            Number of jobs added.
        """
        job_texts, job_ids, job_metadatas = [], [], []

        for i, job in enumerate(jobs):
            job_id = str(job.get("id", f"web_{i}"))
            chroma_id = f"job_{job_id}"

            skills = job.get("skills", [])
            if isinstance(skills, str):
                skills = [s.strip() for s in skills.split(",") if s.strip()]

            text = (
                f"Title: {job.get('title', '')}\n"
                f"Company: {job.get('company', '')}\n"
                f"Location: {job.get('location', '')}\n"
                f"Skills: {', '.join(skills)}\n"
                f"Description: {job.get('description', '')}\n"
                f"Salary: ${job.get('salary_min', 0):,} - ${job.get('salary_max', 0):,}"
            ).strip()

            job_texts.append(text)
            job_ids.append(chroma_id)
            job_metadatas.append({
                "id":               str(job.get("id", i)),
                "title":            str(job.get("title", "")),
                "company":          str(job.get("company", "")),
                "location":         str(job.get("location", "")),
                "salary_min":       int(job.get("salary_min", 0) or 0),
                "salary_max":       int(job.get("salary_max", 0) or 0),
                "work_mode":        str(job.get("work_mode", "")).lower(),
                "job_type":         str(job.get("job_type", "")).lower(),
                "experience_level": str(job.get("experience_level", "")).lower(),
                "country":          str(job.get("country", "")).lower(),
                "apply_url":        str(job.get("apply_url", "")),
                "source":           str(job.get("source", "db")),
            })

        if self.use_tfidf:
            # TF-IDF mode: store corpus internally, also upsert to ChromaDB
            self._corpus_texts.extend(job_texts)
            self._corpus_ids.extend(job_ids)
            self._corpus_metadatas.extend(job_metadatas)
            try:
                self._corpus_embeddings = self.tfidf_vectorizer.fit_transform(self._corpus_texts)
            except Exception as e:
                logger.warning(f"[RAG] TF-IDF fit_transform failed: {e}")
            # Still upsert into ChromaDB for metadata storage
            for idx, jid in enumerate(job_ids):
                try:
                    self.collection.upsert(
                        ids=[jid],
                        documents=[job_texts[idx]],
                        metadatas=[job_metadatas[idx]],
                    )
                except Exception as e:
                    logger.warning(f"[RAG] ChromaDB upsert warning: {e}")
        elif self.embedder:
            # Embed in batches of 128
            BATCH = 128
            for start in range(0, len(job_texts), BATCH):
                batch_texts = job_texts[start:start + BATCH]
                batch_ids   = job_ids[start:start + BATCH]
                batch_meta  = job_metadatas[start:start + BATCH]
                try:
                    embeddings  = self.embedder.encode(batch_texts, show_progress_bar=False)
                    self.collection.upsert(
                        ids=batch_ids,
                        embeddings=embeddings.tolist(),
                        documents=batch_texts,
                        metadatas=batch_meta,
                    )
                except Exception as e:
                    logger.error(f"[RAG] Batch upsert failed: {e}")
        else:
            logger.error("[RAG] No embedding method available, storing documents only")
            for idx, jid in enumerate(job_ids):
                try:
                    self.collection.upsert(
                        ids=[jid],
                        documents=[job_texts[idx]],
                        metadatas=[job_metadatas[idx]],
                    )
                except Exception as e:
                    logger.warning(f"[RAG] ChromaDB upsert warning: {e}")

        logger.info(f"[RAG] Indexed {len(jobs)} jobs into '{self.collection_name}'")
        return len(jobs)

    # ── Retrieval with optional filters ───────────────────────────────────────

    def retrieve_matches(
        self,
        resume_skills: List[str],
        top_k: int = 10,
        threshold: float = 0.3,
        filters: Optional[Dict[str, str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve job matches based on resume skills using semantic similarity.

        Args:
            resume_skills: List of skills extracted from resume.
            top_k:         Number of top matches to return.
            threshold:     Minimum similarity score (0-1).
            filters:       Optional metadata filters, e.g.:
                              {"work_mode": "remote", "job_type": "full-time"}
                           Supported keys: work_mode, job_type, experience_level, country

        Returns:
            List of matching jobs with similarity scores.
        """
        if not resume_skills:
            logger.warning("[RAG] Cannot retrieve without skills")
            return []

        query_text = f"Skills: {', '.join(resume_skills)}"

        # TF-IDF fallback path
        if self.use_tfidf and self._corpus_embeddings is not None:
            try:
                query_vec = self.tfidf_vectorizer.transform([query_text])
                sims = cosine_similarity(query_vec, self._corpus_embeddings)[0]
                top_indices = sims.argsort()[::-1][:top_k]
                matches = []
                for idx in top_indices:
                    if sims[idx] >= threshold:
                        meta = self._corpus_metadatas[idx]
                        meta["similarity_score"] = round(float(sims[idx]), 3)
                        meta["document"] = self._corpus_texts[idx]
                        matches.append(meta)
                logger.info(f"[RAG] TF-IDF retrieved {len(matches)} matches")
                return matches
            except Exception as e:
                logger.error(f"[RAG] TF-IDF retrieval failed: {e}")
                return []

        # SentenceTransformer path
        if self.embedder:
            try:
                query_embedding = self.embedder.encode([query_text])[0].tolist()
            except Exception as e:
                logger.error(f"[RAG] Embedding failed: {e}")
                return []
        else:
            logger.warning("[RAG] No embedder available for retrieval")
            return []

        # Build ChromaDB where clause
        where = self._build_where(filters)

        try:
            kwargs: Dict[str, Any] = {
                "query_embeddings": [query_embedding],
                "n_results":        min(top_k * 2, max(1, self.collection.count())),
                "include":          ["documents", "distances", "metadatas"],
            }
            if where:
                kwargs["where"] = where

            results = self.collection.query(**kwargs)

            matches = []
            if results and results["metadatas"]:
                for i, metadata in enumerate(results["metadatas"][0]):
                    distance   = results["distances"][0][i] if results["distances"] else 1.0
                    similarity = max(0.0, 1.0 - distance)  # cosine distance → similarity

                    if similarity >= threshold:
                        matches.append({
                            **metadata,
                            "similarity_score": round(similarity, 3),
                            "document": results["documents"][0][i] if results["documents"] else "",
                        })

            # Sort by similarity descending and cap
            matches.sort(key=lambda x: x["similarity_score"], reverse=True)
            logger.info(f"[RAG] Retrieved {len(matches[:top_k])} matches")
            return matches[:top_k]

        except Exception as e:
            logger.error(f"[RAG] Query failed: {e}")
            return []

    def search(self, query_text: str, top_k: int = 10, filters: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
        """Alias for search_by_text."""
        return self.search_by_text(query_text, top_k=top_k, filters=filters)

    def search_by_text(
        self,
        query_text: str,
        top_k: int = 10,
        filters: Optional[Dict[str, str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Semantic search for jobs by free-form text query.

        Args:
            query_text: Natural language search query.
            top_k:      Number of results to return.
            filters:    Optional metadata filters (same keys as retrieve_matches).
        """
        # TF-IDF fallback path
        if self.use_tfidf and self._corpus_embeddings is not None:
            try:
                query_vec = self.tfidf_vectorizer.transform([query_text])
                sims = cosine_similarity(query_vec, self._corpus_embeddings)[0]
                top_indices = sims.argsort()[::-1][:top_k]
                matches = []
                for idx in top_indices:
                    meta = self._corpus_metadatas[idx]
                    meta["similarity_score"] = round(float(sims[idx]), 3)
                    meta["document"] = self._corpus_texts[idx]
                    # Apply post-filtering for TF-IDF
                    if filters:
                        meta_filtered = True
                        for key, val in filters.items():
                            if meta.get(key, '').lower() != val.lower():
                                meta_filtered = False
                                break
                        if not meta_filtered:
                            continue
                    matches.append(meta)
                logger.info(f"[RAG] TF-IDF text search returned {len(matches)} results")
                return matches[:top_k]
            except Exception as e:
                logger.error(f"[RAG] TF-IDF text search failed: {e}")
                return []

        if not self.embedder:
            logger.error("[RAG] Embedder not available")
            return []

        try:
            query_embedding = self.embedder.encode([query_text])[0].tolist()
        except Exception as e:
            logger.error(f"[RAG] Embedding failed: {e}")
            return []

        where = self._build_where(filters)

        try:
            total = self.collection.count()
            if total == 0:
                return []

            kwargs: Dict[str, Any] = {
                "query_embeddings": [query_embedding],
                "n_results":        min(top_k, total),
                "include":          ["documents", "distances", "metadatas"],
            }
            if where:
                kwargs["where"] = where

            results = self.collection.query(**kwargs)

            matches = []
            if results and results["metadatas"]:
                for i, metadata in enumerate(results["metadatas"][0]):
                    distance   = results["distances"][0][i] if results["distances"] else 1.0
                    similarity = max(0.0, 1.0 - distance)
                    matches.append({
                        **metadata,
                        "similarity_score": round(similarity, 3),
                        "document": results["documents"][0][i] if results["documents"] else "",
                    })

            matches.sort(key=lambda x: x["similarity_score"], reverse=True)
            logger.info(f"[RAG] Text search returned {len(matches)} results")
            return matches

        except Exception as e:
            logger.error(f"[RAG] Text search failed: {e}")
            return []

    # ── Recommendations ───────────────────────────────────────────────────────

    def generate_recommendations(
        self,
        resume_text: str,
        job_matches: List[Dict[str, Any]],
        max_recommendations: int = 5,
    ) -> Dict[str, Any]:
        """Generate AI recommendations using LLM (requires OpenAI API)."""
        if not self.llm_client:
            return self._fallback_recommendations(job_matches, max_recommendations)

        try:
            jobs_context = "\n".join([
                f"- {j['title']} at {j['company']} ({j['location']}) "
                f"[Match: {j.get('similarity_score', 0)}]"
                for j in job_matches[:max_recommendations]
            ])

            prompt = (
                "Based on this resume and job matches, provide brief recommendations:\n\n"
                f"RESUME:\n{resume_text[:500]}...\n\n"
                f"TOP MATCHES:\n{jobs_context}\n\n"
                "Provide:\n"
                "1. Top 3 job recommendations with reasoning\n"
                "2. 2-3 skill gaps to address\n"
                "3. One actionable next step\n\n"
                "Keep response concise and professional."
            )

            response = self.llm_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=500,
                temperature=0.7,
            )

            return {
                "status": "success",
                "recommendations": response.choices[0].message.content,
                "job_matches": job_matches[:max_recommendations],
            }

        except Exception as e:
            logger.error(f"[RAG] LLM recommendation failed: {e}")
            return self._fallback_recommendations(job_matches, max_recommendations)

    def _fallback_recommendations(
        self,
        job_matches: List[Dict[str, Any]],
        max_recommendations: int,
    ) -> Dict[str, Any]:
        top_jobs = job_matches[:max_recommendations]
        return {
            "status": "success_no_llm",
            "top_matches": top_jobs,
            "message": "Top job matches (without LLM enhancement)",
        }

    # ── Collection management ─────────────────────────────────────────────────

    def clear_collection(self) -> bool:
        """Clear all jobs from the collection."""
        try:
            self.client.delete_collection(name=self.collection_name)
            self.collection = self.client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            logger.info("[RAG] Collection cleared")
            return True
        except Exception as e:
            logger.error(f"[RAG] Clear failed: {e}")
            return False

    def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the current collection."""
        try:
            count = self.collection.count()
            return {
                "collection": self.collection_name,
                "total_jobs": count,
                "model": self.model_name,
                "db_path": self.db_path,
            }
        except Exception as e:
            logger.error(f"[RAG] Stats retrieval failed: {e}")
            return {"total_jobs": 0}

    # ── Internal helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _build_where(filters: Optional[Dict[str, str]]) -> Optional[Dict]:
        """
        Build a ChromaDB ``where`` clause from a plain filter dict.
        Only include filters whose values are non-empty strings.
        Supported keys: work_mode, job_type, experience_level, country
        """
        if not filters:
            return None

        SUPPORTED = {"work_mode", "job_type", "experience_level", "country"}
        conditions = []

        for key, value in filters.items():
            if key in SUPPORTED and value and str(value).strip():
                conditions.append({key: {"$eq": str(value).lower().strip()}})

        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}
