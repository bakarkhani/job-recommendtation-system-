# 🚀 IMPLEMENTATION PLAN — Week 2 BDA Job Recommendation System

> **Project:** AI-Powered Real-Time Job Recommendation System
> **Last Updated:** June 13, 2026
> **Plan Scope:** Tasks 1–9 (Real Data, Web RAG, Engine Upgrade, API, Frontend, Schema, Error Handling, OCR Fix)
> **Current State:** Week 1-2 (KAFKA + SPARK + Flask API) ✅ Completed
> **Goal:** Bring system to Week 3-4 production-grade with live web RAG, polished UI, and bullet-proof error handling

---

## 📊 PROJECT STATUS SNAPSHOT

| Component | Status | Notes |
|-----------|--------|-------|
| Kafka producer/consumer | ✅ Done | `kafka_setup/` |
| Spark batch analytics | ✅ Done | `spark_jobs/analytics.py` |
| Flask API skeleton (16+ endpoints) | ✅ Done | `app/app.py` |
| OCR 3-tier parser (PyMuPDF → pdfplumber → EasyOCR) | ✅ Done (Task 9) | `ai_agents/ocr_parser.py` |
| RAG Engine (TF-IDF + filter support) | ✅ Done (Task 3 partial) | `ai_agents/rag_engine.py` |
| Web Job Fetcher (5 sources) | ✅ Done (Task 2) | `ai_agents/web_job_fetcher.py` |
| Schema migration | ✅ Done (Task 6) | `sql/init_db.py` |
| Kaggle 33K dataset loader | ❌ Missing (Task 1) | Needs `spark_jobs/kaggle_loader.py` |
| Frontend Dataset/Live toggle | ❌ Missing (Task 5) | Needs `app/templates/index.html` rewrite |
| `/jobs/filters`, `/jobs/search/web`, `/data/status`, `/data/load` | ❌ Missing (Task 4) | Needs new endpoints in `app/app.py` |
| `safeFetch()` JS wrapper | ❌ Missing (Task 8) | Needs frontend JS hardening |
| `_seed_rag_if_empty()` (empty state safety) | ✅ Partial | Already in `app/app.py:98` — needs verification across all endpoints |
| `match_reason` + `apply_url` + work mode badges | ❌ Missing (Task 4) | Needs `/recommendations` upgrade |

**Estimated effort:** 6–8 implementation sessions to take system from current state to a fully polished, demo-ready product.

---

## 🗂️ FILE LAYOUT — WHAT GETS CREATED / EDITED

```
week 2 bda/
├── ai_agents/
│   ├── kaggle_loader.py            ← NEW (Task 1)
│   ├── web_job_fetcher.py          ✅ (Task 2 — already exists)
│   ├── rag_engine.py               ✅ (Task 3 — already supports filters)
│   └── ...
├── app/
│   ├── app.py                      ← EDIT (Task 4 endpoints, Task 8 hardening)
│   └── templates/
│       ├── index.html              ← EDIT (Task 5 toggle + cards)
│       └── main.js                 ← NEW (Task 8 safeFetch + 6-state UI)
├── data/
│   ├── jobs_dataset.csv            ✅ (500 synthetic — to be upgraded)
│   └── jobs_kaggle.csv             ← NEW (Task 1 — 33K Kaggle dataset)
├── spark_jobs/
│   └── large_dataset_generator.py  ← EDIT (Task 1 — 5K enhanced synthetic)
├── sql/
│   ├── init_db.py                  ✅ (Task 6 — already migrates 9 columns)
│   └── jobs.db                     ✅ (auto-migrated on startup)
└── tests/
    ├── test_task1_loader.py        ← NEW
    ├── test_task2_web_rag.py       ← NEW
    ├── test_task4_endpoints.py     ← NEW
    └── test_task8_9_errors.py      ← NEW
```

---

## ✅ TASK 1 — Real Data Loader (Kaggle + 5K Synthetic Fallback)

### Objective
Replace the 500-job synthetic CSV with a real-data loader that supports the **LinkedIn Job Postings Kaggle dataset (33,000+ rows)**. If the Kaggle CSV isn't on disk, fall back to a **5,000-row enhanced synthetic generator** with realistic salary ranges, locations, and work modes.

### Current State
- `data/jobs_dataset.csv` contains 500 synthetic jobs.
- `spark_jobs/large_dataset_generator.py` exists but only generates uniformly distributed jobs.

### Files to Create / Modify
- **NEW** `ai_agents/kaggle_loader.py` — main loader class
- **NEW** `data/jobs_dataset_kaggle.csv` — placeholder for Kaggle dump (33K rows expected)
- **MODIFY** `spark_jobs/large_dataset_generator.py` — boost to 5K with realistic distributions

### Implementation Steps

1. **Build `KaggleJobLoader` class** in `ai_agents/kaggle_loader.py`:
   ```python
   class KaggleJobLoader:
       KAGGLE_PATHS = [
           "data/jobs_dataset_kaggle.csv",
           "data/linkedin_jobs.csv",
           "data/postings.csv",
       ]

       def load(self) -> List[Dict]:
           """Try Kaggle paths first; raise FileNotFoundError if none exist."""
           for path in self.KAGGLE_PATHS:
               if os.path.exists(path):
                   return self._parse_kaggle(path)
           raise FileNotFoundError(
               "Kaggle dataset not found. Download from "
               "https://www.kaggle.com/datasets/arshkon/linkedin-job-postings "
               "and place CSV in data/jobs_dataset_kaggle.csv"
           )

       def _parse_kaggle(self, path: str) -> List[Dict]:
           """Normalize Kaggle columns to our internal schema."""
           df = pd.read_csv(path)
           return [
               {
                   "id": row.get("job_id"),
                   "title": row.get("title"),
                   "company": row.get("company_name"),
                   "location": row.get("location"),
                   "skills": self._parse_skills(row.get("job_skills", "")),
                   "salary_min": row.get("min_salary", 0),
                   "salary_max": row.get("max_salary", 0),
                   "work_mode": self._infer_work_mode(row.get("location", ""), row.get("title", "")),
                   "job_type": "full-time",
                   "experience_level": self._infer_experience(row.get("title", "")),
                   "description": row.get("description", ""),
                   "apply_url": row.get("apply_url", ""),
                   "country": self._extract_country(row.get("location", "")),
                   "source": "kaggle",
                   "posted_date": row.get("post_date", datetime.now().isoformat()),
               }
               for _, row in df.iterrows()
           ]
   ```

2. **Infer missing fields heuristically**:
   - `work_mode`: if "remote" in title/location → "remote", "hybrid" → "hybrid", else "on-site"
   - `experience_level`: "senior"/"lead"/"principal" → "senior", "junior"/"entry" → "junior", else "mid"
   - `country`: extract from location string (e.g. "Berlin, Germany" → "Germany")

3. **Upgrade `large_dataset_generator.py`** to 5,000 jobs with realistic distributions:
   - 35% remote, 45% on-site, 20% hybrid
   - Salary ranges by role family:
     - Data/ML: $90K–$180K
     - Backend: $95K–$175K
     - Frontend: $80K–$160K
     - DevOps: $100K–$185K
   - Experience mix: 20% junior, 50% mid, 25% senior, 5% lead
   - 30 distinct companies, 15 distinct cities, 4 countries

4. **Add `/data/status` and `/data/load` endpoints** (overlaps with Task 4):
   - `GET /data/status` → returns `{"source": "kaggle|synthetic", "total_jobs": 33000, "indexed": 33000}`
   - `POST /data/load` → re-loads from disk into SQLite + ChromaDB

5. **Test**: `python -m pytest tests/test_task1_loader.py -v`

### Acceptance Criteria
- [ ] `KaggleJobLoader` successfully loads a 33K-row Kaggle CSV when present
- [ ] Falls back to 5,000 enhanced synthetic jobs when CSV is missing (no exception)
- [ ] All 9 new schema columns populated (work_mode, job_type, experience_level, etc.)
- [ ] Loader handles malformed rows gracefully (skip + log, don't crash)
- [ ] `/data/status` returns correct counts
- [ ] Synthetic generator produces 5K rows in <3 seconds

### Estimated Time
**4–6 hours**

---

## ✅ TASK 2 — Web RAG Retriever (5 Free Sources, No Login)

### Objective
Add a **full RAG-from-web pipeline**: fetch → enrich → index → semantic search. All 5 sources are free with no authentication.

### Current State
- `ai_agents/web_job_fetcher.py` already exists and supports: RemoteOK, Arbeitnow, Jobicy, The Muse, Remotive, Adzuna.
- This task is **mostly complete** — needs verification + integration into the search pipeline.

### Files to Modify
- **MODIFY** `ai_agents/web_job_fetcher.py` — add Adzuna optional + cache layer
- **MODIFY** `app/app.py` — add `/jobs/search/web` endpoint (overlaps with Task 4)

### Implementation Steps

1. **Verify each fetcher works** by running:
   ```bash
   python -c "from ai_agents import WebJobFetcher; f = WebJobFetcher(); jobs = f.fetch_all('data engineer'); print(f'Fetched {len(jobs)} jobs')"
   ```
   Expected: 50–250 jobs across 4–5 sources.

2. **Add result caching** to `WebJobFetcher` (in-memory LRU, 5-min TTL):
   ```python
   from functools import lru_cache
   import time

   @lru_cache(maxsize=128)
   def _cached_fetch(self, source: str, query: str, ts_bucket: int):
       """Bucket timestamp to nearest 5 minutes for cache hits."""
       return self._fetch_source(source, query)
   ```

3. **Add enrichment step** post-fetch:
   - Normalize salary (some APIs return hourly → convert to annual)
   - Extract skills from description via keyword matching
   - Deduplicate by (title + company + location) tuple
   - Add `fetched_at` ISO timestamp

4. **Add `/jobs/search/web` endpoint** in `app/app.py`:
   ```python
   @app.route("/jobs/search/web", methods=["GET", "POST"])
   def search_web_jobs():
       query = request.args.get("q") or (request.json or {}).get("query", "data engineer")
       top_k = int(request.args.get("top_k", 20))
       filters = (request.json or {}).get("filters", {}) if request.is_json else {}
       try:
           fetcher = WebJobFetcher(max_per_source=50)
           jobs = fetcher.fetch_all(query)
           rag = get_rag_engine()
           if rag and jobs:
               rag.add_jobs(jobs)  # index on the fly
           results = rag.search_by_text(query, top_k=top_k, filters=filters) if rag else jobs[:top_k]
           return jsonify({"status": "success", "query": query, "count": len(results), "jobs": results}), 200
       except Exception as e:
           logger.error(f"Web search failed: {e}")
           return jsonify({"status": "error", "jobs": [], "message": str(e)}), 200  # ← never throw 500
   ```

5. **Test** with live requests to all 5 APIs.

### Acceptance Criteria
- [ ] All 5 sources successfully fetch (or gracefully degrade if one is down)
- [ ] Cached results return within 100ms on repeat queries
- [ ] Deduplication removes ~10–20% of duplicate postings
- [ ] `/jobs/search/web` returns 200 OK with jobs array (even if empty)
- [ ] No login or API key required (Adzuna must be optional)

### Estimated Time
**3–4 hours** (most logic exists)

---

## ✅ TASK 3 — RAG Engine Upgrade (Filter Support)

### Objective
Add **filter support** so ChromaDB queries can be narrowed by `work_mode`, `country`, `job_type`, `experience_level`. Currently the engine accepts filters but the frontend can't pass them through.

### Current State
- `RAGEngine._build_where()` (line 527) and `retrieve_matches(filters=...)` (line 252) **already support** these filters in `ai_agents/rag_engine.py`.
- **What's missing:** the API endpoints don't expose filters, and TF-IDF fallback path needs post-filter logic (mostly done).

### Files to Modify
- **MODIFY** `app/app.py` — accept `filters` JSON body in `/jobs/match` and `/jobs/search`

### Implementation Steps

1. **Audit existing filter logic** in `rag_engine.py:374-385` — confirm TF-IDF post-filter works.

2. **Expose filters in `/jobs/match`**:
   ```python
   @app.route("/jobs/match", methods=["POST"])
   def match_jobs():
       body = request.get_json() or {}
       skills = body.get("skills", [])
       filters = body.get("filters", {})  # ← new
       top_k = int(body.get("top_k", 10))
       try:
           rag = get_rag_engine()
           _seed_rag_if_empty(rag)
           matches = rag.retrieve_matches(skills, top_k=top_k, filters=filters) if rag else []
           return jsonify({"status": "success", "matches": matches, "count": len(matches)}), 200
       except Exception as e:
           logger.error(f"match failed: {e}")
           return jsonify({"status": "error", "matches": [], "count": 0, "message": str(e)}), 200
   ```

3. **Add `/jobs/filters` endpoint** — returns available filter values:
   ```python
   @app.route("/jobs/filters", methods=["GET"])
   def get_job_filters():
       try:
           conn = get_db()
           filters = {
               "work_mode": [r[0] for r in conn.execute(
                   "SELECT DISTINCT work_mode FROM jobs WHERE work_mode != '' ORDER BY work_mode"
               ).fetchall()],
               "job_type": [r[0] for r in conn.execute(
                   "SELECT DISTINCT job_type FROM jobs WHERE job_type != '' ORDER BY job_type"
               ).fetchall()],
               "experience_level": [r[0] for r in conn.execute(
                   "SELECT DISTINCT experience_level FROM jobs WHERE experience_level != '' ORDER BY experience_level"
               ).fetchall()],
               "country": [r[0] for r in conn.execute(
                   "SELECT DISTINCT country FROM jobs WHERE country != '' ORDER BY country"
               ).fetchall()][:50],
           }
           conn.close()
           return jsonify({"status": "success", "filters": filters}), 200
       except Exception as e:
           logger.error(f"filters failed: {e}")
           return jsonify({"status": "success", "filters": {}}), 200  # never throw
   ```

4. **Test all 4 filter keys** with curl.

### Acceptance Criteria
- [ ] `GET /jobs/filters` returns at least 3 values per filter key
- [ ] `POST /jobs/match {"skills": ["Python"], "filters": {"work_mode": "remote"}}` returns only remote jobs
- [ ] Empty filter values are ignored (not treated as `""` literal match)
- [ ] Combined filters work with `$and` clause

### Estimated Time
**1–2 hours** (mostly plumbing)

---

## ✅ TASK 4 — New API Endpoints

### Objective
Add 4 new endpoints + upgrade `/recommendations` to include `match_reason`, work mode badges, and `apply_url`.

### Files to Modify
- **MODIFY** `app/app.py` — add 4 endpoints + upgrade `/recommendations`

### Implementation Steps

1. **`GET /jobs/filters`** — see Task 3 above.

2. **`POST /jobs/search/web`** — see Task 2 above.

3. **`GET /data/status`**:
   ```python
   @app.route("/data/status", methods=["GET"])
   def data_status():
       try:
           conn = get_db()
           total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
           kaggle_count = conn.execute("SELECT COUNT(*) FROM jobs WHERE source = 'kaggle'").fetchone()[0]
           web_count = conn.execute("SELECT COUNT(*) FROM jobs WHERE source = 'web'").fetchone()[0]
           conn.close()
           rag = get_rag_engine()
           rag_count = rag.get_collection_stats().get("total_jobs", 0) if rag else 0
           kaggle_csv = os.path.exists(os.path.join(DATA_DIR, "jobs_dataset_kaggle.csv"))
           return jsonify({
               "status": "success",
               "total_jobs": total,
               "kaggle_loaded": kaggle_count,
               "web_fetched": web_count,
               "rag_indexed": rag_count,
               "kaggle_csv_present": kaggle_csv,
               "data_source": "kaggle" if kaggle_count > 1000 else "synthetic",
           }), 200
       except Exception as e:
           logger.error(f"data/status failed: {e}")
           return jsonify({"status": "error", "total_jobs": 0, "message": str(e)}), 200
   ```

4. **`POST /data/load`**:
   ```python
   @app.route("/data/load", methods=["POST"])
   def data_load():
       try:
           loader = KaggleJobLoader()
           try:
               jobs = loader.load()
               source = "kaggle"
           except FileNotFoundError:
               jobs = generate_enhanced_synthetic_jobs(5000)
               source = "synthetic"

           # Write to SQLite
           conn = get_db()
           for job in jobs:
               conn.execute(
                   """INSERT OR REPLACE INTO jobs
                   (id, title, company, location, skills, salary_min, salary_max,
                    work_mode, job_type, experience_level, description, apply_url, country, source, posted_date)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                   (job.get("id"), job["title"], job["company"], job["location"],
                    ",".join(job.get("skills", [])), job.get("salary_min", 0),
                    job.get("salary_max", 0), job.get("work_mode", ""),
                    job.get("job_type", ""), job.get("experience_level", ""),
                    job.get("description", ""), job.get("apply_url", ""),
                    job.get("country", ""), source, job.get("posted_date", ""))
               )
           conn.commit()
           conn.close()

           # Index into RAG
           rag = get_rag_engine()
           if rag:
               _seed_rag_if_empty(rag)
               rag.add_jobs(jobs[:5000])

           return jsonify({"status": "success", "loaded": len(jobs), "source": source}), 200
       except Exception as e:
           logger.error(f"data/load failed: {e}")
           return jsonify({"status": "error", "loaded": 0, "message": str(e)}), 200
   ```

5. **Upgrade `/recommendations`** to include `match_reason`, work mode badges, and `apply_url`:
   ```python
   def _build_match_reason(job: Dict, user_skills: List[str]) -> str:
       """Generate a human-readable reason for why this job matched."""
       job_skills = set(s.lower() for s in job.get("skills", []))
       user_set = set(s.lower() for s in user_skills)
       overlap = job_skills & user_set
       if overlap:
           return f"Matches your skills: {', '.join(list(overlap)[:3])}. Similarity: {job.get('similarity_score', 0)}"
       return f"Similar role profile (score: {job.get('similarity_score', 0)})"

   def _attach_recommendation_fields(jobs: List[Dict], user_skills: List[str]) -> List[Dict]:
       for job in jobs:
           job["match_reason"] = _build_match_reason(job, user_skills)
           job["work_mode_badge"] = job.get("work_mode", "on-site").title()  # "Remote" / "On-Site" / "Hybrid"
           # ensure apply_url is present
           if not job.get("apply_url"):
               job["apply_url"] = f"/jobs/{job.get('id')}"  # fallback deep-link
       return jobs

   @app.route("/recommendations", methods=["POST"])
   def recommendations():
       body = request.get_json() or {}
       resume_text = body.get("resume_text", "")
       user_id = body.get("user_id", "anonymous")
       top_k = int(body.get("top_k", 10))
       try:
           # extract skills from resume text
           parser = get_ocr_parser()
           skills = parser.extract_skills(resume_text) if parser else []

           rag = get_rag_engine()
           _seed_rag_if_empty(rag)
           matches = rag.retrieve_matches(skills, top_k=top_k) if rag else []
           matches = _attach_recommendation_fields(matches, skills)

           return jsonify({
               "status": "success",
               "user_id": user_id,
               "extracted_skills": skills,
               "recommendations": matches,
               "count": len(matches),
           }), 200
       except Exception as e:
           logger.error(f"recommendations failed: {e}")
           return jsonify({"status": "error", "recommendations": [], "count": 0, "message": str(e)}), 200
   ```

### Acceptance Criteria
- [ ] All 4 new endpoints return 200 OK (even on error)
- [ ] `/data/status` reports correct counts within 100ms
- [ ] `/data/load` reloads DB and ChromaDB in <30s for 33K jobs
- [ ] `/recommendations` response includes `match_reason`, `work_mode_badge`, `apply_url` on every item

### Estimated Time
**4–5 hours**

---

## ✅ TASK 5 — Frontend Toggle (Dataset vs Live Web RAG)

### Objective
The **most visible change**: a slide toggle between **Dataset mode** (offline, your 33K indexed jobs) and **Live Web RAG mode** (real-time fetch from web APIs). Job cards gain remote/on-site/hybrid badges, salary, experience level, and a direct Apply button.

### Files to Modify
- **MODIFY** `app/templates/index.html` — add toggle + redesigned cards
- **NEW** `app/templates/main.js` — frontend logic with `safeFetch()`

### Implementation Steps

1. **Add a top-bar mode toggle** to `index.html`:
   ```html
   <div class="mode-toggle">
     <span class="mode-label">Dataset</span>
     <label class="switch">
       <input type="checkbox" id="modeToggle" />
       <span class="slider"></span>
     </label>
     <span class="mode-label">Live Web RAG</span>
   </div>
   ```

2. **Add 4-column filter bar** (work_mode, country, job_type, experience_level) populated from `/jobs/filters`:
   ```html
   <div class="filter-bar">
     <select id="filter-work-mode"><option value="">All Work Modes</option></select>
     <select id="filter-country"><option value="">All Countries</option></select>
     <select id="filter-job-type"><option value="">All Job Types</option></select>
     <select id="filter-experience-level"><option value="">All Levels</option></select>
   </div>
   ```

3. **Redesign job card** with badges + Apply button:
   ```html
   <div class="job-card">
     <h3 class="job-title">{title}</h3>
     <p class="job-company">{company} • {location}</p>
     <div class="job-badges">
       <span class="badge badge-remote">🛰️ {work_mode}</span>
       <span class="badge badge-level">⭐ {experience_level}</span>
       <span class="badge badge-type">💼 {job_type}</span>
     </div>
     <p class="job-salary">💰 ${salary_min} – ${salary_max}</p>
     <p class="job-skills">🔧 {skills}</p>
     <p class="match-reason">💡 {match_reason}</p>
     <a href="{apply_url}" target="_blank" class="apply-btn">Apply →</a>
   </div>
   ```

4. **In `main.js`, branch on toggle state**:
   ```javascript
   async function searchJobs(query, filters) {
     const mode = document.getElementById('modeToggle').checked ? 'web' : 'dataset';
     const endpoint = mode === 'web' ? '/jobs/search/web' : '/jobs/search';
     const body = mode === 'web'
       ? { query, filters, top_k: 20 }
       : { query, filters, top_k: 20 };
     return safeFetch(endpoint, { method: 'POST', body: JSON.stringify(body) });
   }
   ```

5. **CSS for toggle** (slide switch + badge colors):
   - `.slider` uses `transform: translateX(26px)` for the "on" state
   - `.badge-remote` = green, `.badge-level` = purple, `.badge-type` = blue

### Acceptance Criteria
- [ ] Toggle visually slides between Dataset and Live Web RAG
- [ ] Job cards show all 4 badges + salary + Apply button
- [ ] Live mode actually hits the web APIs (network tab shows requests)
- [ ] Filters update results without page reload
- [ ] Apply button opens `apply_url` in new tab

### Estimated Time
**5–7 hours** (heaviest frontend work)

---

## ✅ TASK 6 — Schema Migration on Startup

### Objective
Automatically add 9 new columns to existing `jobs.db` on startup without breaking anything.

### Current State
- ✅ **Already implemented** in `sql/init_db.py:migrate_db()` (lines 120–145)
- Runs on every `init_db()` call; uses `ALTER TABLE ADD COLUMN` with `try/except OperationalError` to ignore "column already exists".

### What's Done
```python
NEW_COLUMNS = [
    ("jobs", "source",            "TEXT DEFAULT 'kaggle'"),
    ("jobs", "posted_date",       "TEXT DEFAULT (DATE('now'))"),
    ("jobs", "created_at",        "DATETIME DEFAULT CURRENT_TIMESTAMP"),
    ("jobs", "work_mode",         "TEXT DEFAULT ''"),
    ("jobs", "job_type",          "TEXT DEFAULT ''"),
    ("jobs", "experience_level",  "TEXT DEFAULT ''"),
    ("jobs", "description",       "TEXT DEFAULT ''"),
    ("jobs", "apply_url",         "TEXT DEFAULT ''"),
    ("jobs", "country",           "TEXT DEFAULT ''"),
]
```

### What's Missing
- Wire `init_db()` to run automatically on Flask app startup
- Add a smoke test that confirms migration is idempotent

### Implementation Steps

1. **Add startup hook in `app/app.py`** (top of file, before route definitions):
   ```python
   from sql.init_db import init_db
   try:
       init_db()  # creates jobs.db and runs migrate_db()
       logger.info("[Flask] DB schema ready (migrated if needed)")
   except Exception as e:
       logger.error(f"[Flask] DB init failed: {e}")
   ```

2. **Add a test** in `tests/test_task8_9_errors.py`:
   ```python
   def test_migration_is_idempotent():
       from sql.init_db import migrate_db
       migrate_db()  # first call: adds columns
       migrate_db()  # second call: should be no-op
       assert True
   ```

### Acceptance Criteria
- [x] Existing `jobs.db` gets the 9 new columns on first run
- [x] Re-running migration is a no-op (doesn't throw "duplicate column")
- [ ] Flask app auto-runs migration on startup (currently only on explicit `init_db.py` call)

### Estimated Time
**30 minutes** (almost done)

---

## ✅ TASK 8 — Fix "Failed to load job suggestions" Error

### Objective
Two root causes working together: (1) `rag.get_collection_stats()` throws on missing ChromaDB dir, (2) frontend `fetch()` has no error handling. Three-part fix.

### Current State
- ✅ `_seed_rag_if_empty()` already exists in `app/app.py:98` — good
- ✅ `RAGEngine.get_collection_stats()` already returns `{"total_jobs": 0}` on exception (line 522) — good
- ❌ Frontend `safeFetch()` wrapper not yet implemented
- ❌ Not all endpoints use `_seed_rag_if_empty()`

### Files to Modify
- **MODIFY** `app/app.py` — wrap all endpoints in try/except returning 200
- **NEW** `app/templates/main.js` — `safeFetch()` + 📭 empty state UI

### Implementation Steps

1. **Audit every endpoint in `app/app.py`** and ensure each one:
   - Returns HTTP 200 (never throws 500)
   - Returns `{"status": "success", "<data>": []}` on success
   - Returns `{"status": "error", "<data>": [], "message": "..."}` on exception
   - Calls `_seed_rag_if_empty(rag)` before RAG operations

2. **Add `safeFetch()` to `main.js`**:
   ```javascript
   async function safeFetch(url, options = {}) {
     try {
       const response = await fetch(url, {
         ...options,
         headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
       });
       if (!response.ok) {
         console.warn(`[safeFetch] ${url} returned ${response.status}`);
         return { status: 'error', data: [], message: `HTTP ${response.status}` };
       }
       const data = await response.json();
       return { status: 'success', data: data.data || data.matches || data.jobs || data.recommendations || data, raw: data };
     } catch (err) {
       console.error(`[safeFetch] ${url} network error:`, err);
       return { status: 'error', data: [], message: err.message };
     }
   }
   ```

3. **Add 📭 empty state component**:
   ```html
   <div id="empty-state" class="hidden">
     <span class="empty-icon">📭</span>
     <h3>No job suggestions yet</h3>
     <p>The system needs data to find matches for you.</p>
     <button id="load-data-btn" class="primary-btn">Load Data</button>
   </div>
   ```
   ```javascript
   function renderResults({ status, data }) {
     if (status === 'error' || !data || data.length === 0) {
       document.getElementById('empty-state').classList.remove('hidden');
       return;
     }
     document.getElementById('empty-state').classList.add('hidden');
     // ... render cards
   }
   ```

4. **Wire "Load Data" button to `/data/load` and re-search**.

### Acceptance Criteria
- [ ] No endpoint returns HTTP 500 in any failure path
- [ ] Frontend never shows raw "Query connection error" to user
- [ ] Cold-start (no data) shows 📭 empty state with "Load Data" button
- [ ] After clicking "Load Data", search re-runs and shows results

### Estimated Time
**3–4 hours**

---

## ✅ TASK 9 — CV Upload + OCR Fix (3-Tier Fallback)

### Objective
Replace `pdf2image` (requires poppler) with a 3-strategy chain: **PyMuPDF → pdfplumber → EasyOCR**. Raise `ResumeExtractionError` (not swallowed) when all fail. Frontend shows 6 explicit states.

### Current State
- ✅ **Already implemented** in `ai_agents/ocr_parser.py` (lines 184–232)
- ✅ PyMuPDF tier (line 234), pdfplumber tier (line 245), EasyOCR tier (line 256)
- ✅ `ResumeExtractionError` raised (line 229) when all tiers fail
- ✅ 3 imports of `ResumeExtractionError` already in `app/app.py:37`

### What's Missing
- Frontend 6-state UI (idle → uploading → parsing → success → warn → error)
- "Paste text instead" textarea fallback
- Endpoint returns clean JSON with `hint` field

### Files to Modify
- **MODIFY** `app/app.py` — `/resume/upload` returns proper error JSON
- **MODIFY** `app/templates/main.js` — 6-state UI + paste fallback

### Implementation Steps

1. **Wrap `/resume/upload` to convert `ResumeExtractionError` to clean JSON**:
   ```python
   @app.route("/resume/upload", methods=["POST"])
   def upload_resume():
       if 'file' not in request.files:
           return jsonify({"status": "error", "stage": "upload", "message": "No file provided", "hint": "Use multipart form field 'file'"}), 200
       file = request.files['file']
       if not file.filename:
           return jsonify({"status": "error", "stage": "upload", "message": "Empty filename", "hint": "Choose a PDF or image file"}), 200

       try:
           save_path = os.path.join(UPLOAD_DIR, file.filename)
           file.save(save_path)
       except Exception as e:
           return jsonify({"status": "error", "stage": "upload", "message": str(e), "hint": "Check write permissions on data/uploads/"}), 200

       try:
           parser = get_ocr_parser()
           text = parser.extract_text(save_path)
           skills = parser.extract_skills(text)
           email = parser.extract_email(text)
       except ResumeExtractionError as e:
           return jsonify({
               "status": "error",
               "stage": "parsing",
               "message": str(e),
               "hint": "All 3 extraction strategies failed. Try: (1) re-export the PDF with a text layer, (2) upload an image instead, or (3) paste your resume text directly below.",
           }), 200
       except Exception as e:
           return jsonify({"status": "error", "stage": "parsing", "message": f"Unexpected error: {e}", "hint": "Try a different file or paste text"}), 200

       # Success: store in DB
       try:
           conn = get_db()
           cursor = conn.execute(
               "INSERT INTO users (name, email, resume_path, skills) VALUES (?, ?, ?, ?)",
               (file.filename, email or "", save_path, ",".join(skills))
           )
           conn.commit()
           user_id = cursor.lastrowid
           conn.close()
       except Exception as e:
           logger.warning(f"[Flask] User insert failed: {e}")
           user_id = None

       return jsonify({
           "status": "success",
           "stage": "success",
           "user_id": user_id,
           "filename": file.filename,
           "skills": skills,
           "skill_count": len(skills),
           "email": email,
           "text_preview": text[:300],
           "text_length": len(text),
       }), 200
   ```

2. **Add 6-state UI in `main.js`**:
   ```javascript
   const STATES = {
     IDLE:     { msg: '📁 Drop your resume PDF or click to upload', cls: 'idle' },
     UPLOADING:{ msg: '⏳ Uploading…', cls: 'uploading' },
     PARSING:  { msg: '🔍 Extracting text (3 strategies)…', cls: 'parsing' },
     SUCCESS:  { msg: '✅ Found N skills!', cls: 'success' },
     WARN:     { msg: '⚠️ Partial extraction. Paste text below for better results.', cls: 'warn' },
     ERROR:    { msg: '❌ Could not parse file. Try paste text instead.', cls: 'error' },
   };
   function setState(stateKey, extra = {}) {
     const state = STATES[stateKey];
     document.getElementById('upload-status').textContent = extra.msg || state.msg;
     document.getElementById('upload-status').className = `status ${state.cls}`;
   }
   ```

3. **Add "paste text instead" textarea fallback**:
   ```html
   <details class="paste-fallback">
     <summary>📋 Paste your resume text instead</summary>
     <textarea id="paste-text" rows="10" placeholder="Paste resume text here…"></textarea>
     <button id="parse-paste-btn" class="secondary-btn">Parse Text</button>
   </details>
   ```
   ```javascript
   document.getElementById('parse-paste-btn').onclick = async () => {
     const text = document.getElementById('paste-text').value.trim();
     if (!text) return setState('ERROR', { msg: '⚠️ No text to parse' });
     setState('PARSING');
     const result = await safeFetch('/resume/parse', { method: 'POST', body: JSON.stringify({ text }) });
     if (result.status === 'success') {
       setState('SUCCESS', { msg: `✅ Found ${result.raw.skills?.length || 0} skills!` });
       triggerJobSearch(result.raw.skills || []);
     } else {
       setState('ERROR', { msg: `❌ ${result.raw.message || 'Parse failed'}` });
     }
   };
   ```

4. **Wire upload button** to walk through all 6 states:
   ```javascript
   document.getElementById('upload-btn').onclick = async () => {
     const fileInput = document.getElementById('resume-file');
     if (!fileInput.files[0]) return setState('ERROR', { msg: '⚠️ Choose a file first' });
     setState('UPLOADING');
     const form = new FormData();
     form.append('file', fileInput.files[0]);
     // After ~200ms move to PARSING for UX feel
     setTimeout(() => setState('PARSING'), 200);
     const result = await safeFetch('/resume/upload', { method: 'POST', body: form, headers: {} });
     if (result.status === 'success') {
       setState('SUCCESS', { msg: `✅ Found ${result.raw.skill_count} skills!` });
       triggerJobSearch(result.raw.skills || []);
     } else if (result.raw.stage === 'parsing') {
       setState('WARN');
     } else {
       setState('ERROR', { msg: `❌ ${result.raw.message}` });
     }
   };
   ```

### Acceptance Criteria
- [x] OCR works without poppler (uses PyMuPDF first, no system deps)
- [x] 3-tier fallback chain (PyMuPDF → pdfplumber → EasyOCR)
- [x] `ResumeExtractionError` raised (not silently returned as empty string)
- [ ] Frontend shows 6 explicit states with clear messaging
- [ ] "Paste text instead" textarea is always available as nuclear fallback
- [ ] All upload errors include a `hint` field with actionable advice

### Estimated Time
**3–4 hours** (backend done, frontend to do)

---

## 📅 RECOMMENDED EXECUTION ORDER

| Order | Task | Why this order |
|-------|------|----------------|
| 1 | **Task 6** (Schema migration) | 30 min, unblocks everything else |
| 2 | **Task 1** (Real data loader) | Provides content for Tasks 2, 3, 4 |
| 3 | **Task 3** (RAG filter plumbing) | 1–2 hr, mostly API wiring |
| 4 | **Task 4** (New endpoints) | Builds on Tasks 1+3 |
| 5 | **Task 2** (Web RAG verification) | Validates the `/jobs/search/web` path |
| 6 | **Task 8** (Frontend safeFetch + empty state) | 3–4 hr, biggest UX win |
| 7 | **Task 9** (CV upload 6-state UI) | 3–4 hr, depends on Task 8 patterns |
| 8 | **Task 5** (Frontend toggle) | 5–7 hr, last because it integrates everything |

**Total estimated effort: 24–33 hours** of focused implementation.

---

## 🧪 TESTING CHECKLIST

After each task, run these verifications:

```bash
# Task 1
python -c "from ai_agents.kaggle_loader import KaggleJobLoader; print(KaggleJobLoader().load()[:1])"

# Task 2
python -c "from ai_agents import WebJobFetcher; print(len(WebJobFetcher().fetch_all('python')))"

# Task 3
curl -X POST http://localhost:5000/jobs/match -H "Content-Type: application/json" \
  -d '{"skills":["Python"],"filters":{"work_mode":"remote"}}'

# Task 4
curl http://localhost:5000/jobs/filters
curl http://localhost:5000/data/status
curl -X POST http://localhost:5000/data/load

# Task 6
python -c "from sql.init_db import migrate_db; migrate_db(); migrate_db(); print('OK')"

# Task 8
# Cold start the app, then:
curl http://localhost:5000/jobs/match -X POST -H "Content-Type: application/json" -d '{}'
# Should return 200 with empty matches, NOT throw 500

# Task 9
# Upload a corrupted PDF and verify JSON contains "hint" field
```

---

## 📦 DELIVERABLES SUMMARY

When all 9 tasks are done, the system will have:

- ✅ **Real data** — 33K Kaggle jobs OR 5K enhanced synthetic fallback
- ✅ **Live web RAG** — 5 free sources, no login, cached, deduplicated
- ✅ **Filtered search** — by work_mode, country, job_type, experience_level
- ✅ **4 new API endpoints** — `/jobs/filters`, `/jobs/search/web`, `/data/status`, `/data/load`
- ✅ **Rich recommendations** — match_reason, work mode badges, apply_url on every card
- ✅ **Beautiful UI** — slide toggle between Dataset and Live modes, 4 filter dropdowns, badge-styled cards
- ✅ **Auto schema migration** — runs on startup, idempotent, non-breaking
- ✅ **No 500 errors** — every endpoint catches exceptions, returns 200 + empty array
- ✅ **Friendly empty states** — 📭 "No suggestions" with "Load Data" button
- ✅ **Robust OCR** — 3-tier fallback, no poppler dependency, "paste text" nuclear option
- ✅ **6-state upload UI** — idle → uploading → parsing → success/warn/error

---

## 🎯 SUCCESS METRICS

| Metric | Target | How to measure |
|--------|--------|----------------|
| Cold-start success | 100% | App boots with empty DB, no crashes |
| Job match latency | <500ms | Time from POST /jobs/match to response |
| OCR success rate | >90% | 3-tier chain success on test PDFs |
| Web fetcher uptime | >80% | At least 3/5 sources succeed on any call |
| Frontend errors | 0 | No raw "Query connection error" in console |
| Endpoints returning 200 | 100% | All 20+ endpoints return 200 even on failure |
| End-to-end demo | <60s | Upload resume → see matches → click apply |

---

**Plan complete. Begin implementation in the order above. Mark each task's acceptance criteria as you go.**


