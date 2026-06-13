"""
Week 1 & Task 1 – Dataset Collection & Spark DataFrame Loading (Upgraded)
--------------------------------------------------------------------------
1. Scans for LinkedIn Job Postings Kaggle dataset (e.g. data/*linkedin*.csv)
2. If found, normalises it (up to 33,000+ real jobs)
3. If not found, generates an enhanced 5,000-job synthetic fallback dataset with:
   - Realistic salary ranges ($40K-$250K) tailored by title/experience
   - Real city/country locations
   - Explicit work modes (remote, on-site, hybrid)
   - Job types and experience levels
4. Loads it into Apache Spark DataFrames (if available) and runs analytics queries
5. Saves all data directly to SQLite database using transaction batches
"""

import os
import sys
import random
import csv
import sqlite3
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

# Try importing PySpark
try:
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F
    from pyspark.sql.types import (
        StructType, StructField, StringType, FloatType, IntegerType
    )
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False

DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
CSV_PATH  = os.path.join(DATA_DIR, 'jobs_dataset.csv')
DB_PATH   = os.path.join(os.path.dirname(__file__), '..', 'sql', 'jobs.db')

# ─────────────────────────────────────────────────────────────────────────────
# Technical Skills Dictionary for local matching
# ─────────────────────────────────────────────────────────────────────────────
SKILLS_POOL = [
    "Python", "Spark", "Kafka", "SQL", "Java", "Scala",
    "TensorFlow", "PyTorch", "Docker", "Kubernetes",
    "AWS", "Azure", "GCP", "Hadoop", "Airflow",
    "React", "Node.js", "PostgreSQL", "MongoDB", "Redis",
    "Tableau", "Power BI", "dbt", "Snowflake", "Databricks",
    "JavaScript", "TypeScript", "NoSQL", "CI/CD", "Git"
]

def _extract_skills_locally(text: str) -> List[str]:
    text_lower = text.lower()
    return [s for s in SKILLS_POOL if s.lower() in text_lower]

# ─────────────────────────────────────────────────────────────────────────────
# STEP 1 – Check for LinkedIn CSV or generate enhanced 5,000-job synthetic
# ─────────────────────────────────────────────────────────────────────────────

REAL_LOCATIONS = [
    ("San Francisco", "US"),
    ("New York", "US"),
    ("Seattle", "US"),
    ("Austin", "US"),
    ("Boston", "US"),
    ("Chicago", "US"),
    ("London", "GB"),
    ("Manchester", "GB"),
    ("Berlin", "DE"),
    ("Munich", "DE"),
    ("Toronto", "CA"),
    ("Vancouver", "CA"),
    ("Paris", "FR"),
    ("Singapore", "SG"),
    ("Sydney", "AU"),
    ("Melbourne", "AU"),
    ("Tokyo", "JP"),
    ("Dublin", "IE"),
    ("Amsterdam", "NL"),
]

TITLES_BY_EXP = [
    # (Title, Experience Level)
    ("Data Engineer", "junior"),
    ("Data Engineer", "mid"),
    ("Data Engineer", "senior"),
    ("Data Engineer", "lead"),
    ("ML Engineer", "mid"),
    ("ML Engineer", "senior"),
    ("Backend Developer", "junior"),
    ("Backend Developer", "mid"),
    ("Backend Developer", "senior"),
    ("Data Scientist", "junior"),
    ("Data Scientist", "mid"),
    ("Data Scientist", "senior"),
    ("DevOps Engineer", "mid"),
    ("DevOps Engineer", "senior"),
    ("Frontend Developer", "junior"),
    ("Frontend Developer", "mid"),
    ("Cloud Architect", "lead"),
    ("Software Engineer", "junior"),
    ("Software Engineer", "mid"),
    ("Software Engineer", "senior"),
    ("Software Engineer", "lead"),
    ("Analytics Engineer", "mid"),
    ("Analytics Engineer", "senior"),
]

COMPANIES = [
    "Google", "Meta", "Amazon", "Microsoft", "Netflix", "Stripe", "Airbnb", 
    "Uber", "LinkedIn", "Shopify", "Databricks", "Snowflake", "OpenAI", 
    "Scale AI", "Figma", "Spotify", "Notion", "Dropbox"
]

def random_date(days_back=90):
    d = datetime.now() - timedelta(days=random.randint(0, days_back))
    return d.strftime('%Y-%m-%d')

def find_linkedin_csv() -> Optional[str]:
    """Scan data directory for any CSV matching *linkedin*."""
    if not os.path.exists(DATA_DIR):
        return None
    for f in os.listdir(DATA_DIR):
        if f.endswith('.csv') and 'linkedin' in f.lower() and f != 'jobs_dataset.csv':
            return os.path.join(DATA_DIR, f)
    return None

def load_linkedin_dataset(csv_path: str) -> str:
    """Load and normalize real jobs from LinkedIn Kaggle CSV."""
    print(f"[dataset] Normalizing LinkedIn dataset from: {csv_path}")
    
    os.makedirs(DATA_DIR, exist_ok=True)
    header = ["id", "title", "company", "location", "skills", "salary_min", "salary_max", "source", "posted_date", "work_mode", "job_type", "experience_level", "description", "apply_url", "country"]
    
    normalized_rows = []
    
    with open(csv_path, newline='', encoding='utf-8', errors='ignore') as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            title = row.get('title') or row.get('job_title') or 'Data Professional'
            
            company = row.get('company_name') or row.get('company')
            if not company and row.get('company_id'):
                company = f"Company {row.get('company_id')}"
            if not company:
                company = 'Unknown Company'
                
            location = row.get('location') or 'Remote'
            
            # Parse or extract skills
            skills_val = row.get('skills_desc') or row.get('skills') or ''
            if skills_val:
                skills = skills_val.replace(',', '|').replace(';', '|').replace(' ', '|')
                skills = '|'.join([s.strip() for s in skills.split('|') if s.strip()])
            else:
                skills = "|".join(_extract_skills_locally(title + " " + (row.get('description') or '')))
                if not skills:
                    skills = "Python|SQL"
            
            # Salaries
            sal_min = 0.0
            sal_max = 0.0
            if row.get('med_salary'):
                sal_min = float(row.get('med_salary'))
                sal_max = sal_min
            else:
                if row.get('min_salary'):
                    sal_min = float(row.get('min_salary'))
                if row.get('max_salary'):
                    sal_max = float(row.get('max_salary'))
            
            # Normalize hourly/contract salaries to annual
            if sal_min > 0 and sal_min < 1000:
                sal_min *= 2000
                sal_max *= 2000
                
            # Sensible fallback salaries based on title
            if sal_min == 0:
                base = 65000 if 'junior' in title.lower() else 140000 if ('senior' in title.lower() or 'lead' in title.lower()) else 100000
                sal_min = float(base + random.randint(-15, 15) * 1000)
                sal_max = sal_min + float(random.randint(15, 45) * 1000)
            
            source = 'linkedin_kaggle'
            
            posted_date = row.get('posted_date') or row.get('listed_time') or datetime.now().strftime('%Y-%m-%d')
            if posted_date.isdigit():
                try:
                    ts = int(posted_date) / 1000
                    posted_date = datetime.fromtimestamp(ts).strftime('%Y-%m-%d')
                except Exception:
                    posted_date = datetime.now().strftime('%Y-%m-%d')
            
            # Work mode mapping
            work_mode_raw = (row.get('work_mode') or row.get('formatted_work_type') or row.get('work_type') or '').lower()
            work_mode = 'on-site'
            if 'remote' in work_mode_raw:
                work_mode = 'remote'
            elif 'hybrid' in work_mode_raw:
                work_mode = 'hybrid'
                
            # Job type mapping
            job_type_raw = (row.get('job_type') or row.get('work_type') or 'full-time').lower()
            job_type = 'full-time'
            if 'part' in job_type_raw:
                job_type = 'part-time'
            elif 'contract' in job_type_raw or 'temp' in job_type_raw:
                job_type = 'contract'
                
            # Experience level mapping
            exp_raw = (row.get('experience_level') or row.get('formatted_experience_level') or '').lower()
            experience_level = 'mid'
            if 'junior' in exp_raw or 'entry' in exp_raw or 'associate' in exp_raw:
                experience_level = 'junior'
            elif 'senior' in exp_raw or 'mid-senior' in exp_raw:
                experience_level = 'senior'
            elif 'lead' in exp_raw or 'director' in exp_raw or 'manager' in exp_raw or 'executive' in exp_raw or 'principal' in exp_raw:
                experience_level = 'lead'
                
            description = row.get('description') or row.get('job_description') or 'No description provided.'
            apply_url = row.get('apply_url') or row.get('job_posting_url') or row.get('application_url') or f"https://www.linkedin.com/jobs/view/{row.get('job_id', i)}"
            
            country = row.get('country') or ''
            if not country:
                if ',' in location:
                    country = location.split(',')[-1].strip()
                else:
                    country = 'US'
            
            normalized_rows.append([
                i + 1, title, company, location, skills, sal_min, sal_max,
                source, posted_date, work_mode, job_type, experience_level,
                description[:1500].replace('\n', ' ').replace('"', '""'),
                apply_url, country
            ])
            
    with open(CSV_PATH, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(normalized_rows)
        
    print(f"[dataset] Processed {len(normalized_rows)} jobs from Kaggle CSV -> {CSV_PATH}")
    return CSV_PATH

def generate_enhanced_synthetic_dataset(n: int = 5000) -> str:
    """Generate realistic 5,000 synthetic jobs as fallback."""
    os.makedirs(DATA_DIR, exist_ok=True)
    header = "id,title,company,location,skills,salary_min,salary_max,source,posted_date,work_mode,job_type,experience_level,description,apply_url,country\n"
    rows = []
    
    for i in range(1, n + 1):
        title, exp_level = random.choice(TITLES_BY_EXP)
        company = random.choice(COMPANIES)
        loc, country = random.choice(REAL_LOCATIONS)
        
        # Select realistic skills
        role_skills = random.sample(SKILLS_POOL, k=random.randint(3, 7))
        skills = "|".join(role_skills)
        
        # Calculate realistic salaries tailored to title/experience level
        if exp_level == 'junior':
            s_min = random.randint(45, 75) * 1000
            s_max = s_min + random.randint(10, 25) * 1000
        elif exp_level == 'mid':
            s_min = random.randint(80, 120) * 1000
            s_max = s_min + random.randint(15, 35) * 1000
        elif exp_level == 'senior':
            s_min = random.randint(125, 175) * 1000
            s_max = s_min + random.randint(20, 50) * 1000
        else: # lead / principal
            s_min = random.randint(180, 215) * 1000
            s_max = s_min + random.randint(25, 60) * 1000
            
        work_mode = random.choice(["remote", "on-site", "hybrid"])
        job_type = random.choice(["full-time", "full-time", "contract", "part-time"])
        source = random.choice(["kaggle_synthetic", "adzuna_mock", "jsearch_mock"])
        date = random_date()
        
        # Formulate descriptions
        description = (
            f"Seeking a talented {title} to join our high-performing team. "
            f"You will work closely with other engineers and scientists to deploy systems. "
            f"Key technologies: {', '.join(role_skills)}. "
            f"Must have {exp_level} level experience in related technologies. "
            f"Excellent communication and collaboration skills are required."
        )
        
        apply_url = f"https://apply.realjobs.com/positions/{company.lower()}-{i}"
        
        rows.append(
            f'{i},"{title}","{company}","{loc}","{skills}",{s_min},{s_max},'
            f'"{source}","{date}","{work_mode}","{job_type}","{exp_level}",'
            f'"{description}","{apply_url}","{country}"'
        )

    with open(CSV_PATH, 'w', encoding='utf-8') as f:
        f.write(header)
        f.write('\n'.join(rows))

    print(f"[dataset] Generated {n} enhanced synthetic records fallback -> {CSV_PATH}")
    return CSV_PATH

# -----------------------------------------------------------------------------
# STEP 2 – Spark DataFrame loading & SparkSQL queries
# -----------------------------------------------------------------------------

SCHEMA = StructType([
    StructField("id",               IntegerType(), True),
    StructField("title",            StringType(),  True),
    StructField("company",          StringType(),  True),
    StructField("location",         StringType(),  True),
    StructField("skills",           StringType(),  True),
    StructField("salary_min",       FloatType(),   True),
    StructField("salary_max",       FloatType(),   True),
    StructField("source",           StringType(),  True),
    StructField("posted_date",      StringType(),  True),
    StructField("work_mode",        StringType(),  True),
    StructField("job_type",         StringType(),  True),
    StructField("experience_level", StringType(),  True),
    StructField("description",      StringType(),  True),
    StructField("apply_url",        StringType(),  True),
    StructField("country",          StringType(),  True),
]) if SPARK_AVAILABLE else None

def run_spark_pipeline(csv_path: str):
    """Load CSV → clean → SparkSQL analytics."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hadoop_dir = os.path.join(base_dir, "hadoop")
    if os.path.exists(hadoop_dir):
        os.environ["HADOOP_HOME"] = hadoop_dir
        hadoop_bin = os.path.join(hadoop_dir, "bin")
        if hadoop_bin not in os.environ.get("PATH", ""):
            os.environ["PATH"] = hadoop_bin + os.pathsep + os.environ.get("PATH", "")

    spark = (
        SparkSession.builder
        .appName("BDA_Week1_JobLoader")
        .master("local[*]")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.sql.shuffle.partitions", "4")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    df_raw = (
        spark.read
        .option("header", "true")
        .option("quote", '"')
        .option("escape", '"')
        .schema(SCHEMA)
        .csv(csv_path)
    )
    print(f"\n[spark] Raw records loaded : {df_raw.count():,}")

    df_clean = (
        df_raw
        .dropDuplicates(["title", "company", "location"])
        .dropna(subset=["title", "company"])
        .withColumn("avg_salary", F.round((F.col("salary_min") + F.col("salary_max")) / 2, 2))
        .cache()
    )
    print(f"[spark] Clean records      : {df_clean.count():,}")

    df_clean.createOrReplaceTempView("jobs")

    print("\n[SparkSQL] Top 5 locations by job count:")
    spark.sql("""
        SELECT location, COUNT(*) AS job_count
        FROM jobs
        GROUP BY location
        ORDER BY job_count DESC
        LIMIT 5
    """).show()

    print("[SparkSQL] Average salary by title:")
    spark.sql("""
        SELECT title, ROUND(AVG(avg_salary), 0) AS avg_sal
        FROM jobs
        GROUP BY title
        ORDER BY avg_sal DESC
        LIMIT 10
    """).show()

    spark.stop()
    print("[spark] Spark session stopped.")
    return df_clean

# ─────────────────────────────────────────────────────────────────────────────
# STEP 3 – Persist full CSV to SQLite
# ─────────────────────────────────────────────────────────────────────────────

def load_csv_to_sqlite(csv_path: str, limit: int = 50000):
    """Read CSV and insert all rows into SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM jobs")

    with open(csv_path, newline='', encoding='utf-8', errors='ignore') as f:
        reader = csv.DictReader(f)
        rows = []
        for i, row in enumerate(reader):
            if i >= limit:
                break
            skills = row.get('skills', '').replace('|', ', ')
            
            # Parse salaries
            try:
                s_min = float(row.get('salary_min') or 0)
                s_max = float(row.get('salary_max') or 0)
            except ValueError:
                s_min = 0.0
                s_max = 0.0

            rows.append((
                row.get('title', 'Untitled'),
                row.get('company', 'Unknown'),
                row.get('location', 'Remote'),
                skills,
                s_min,
                s_max,
                row.get('source', 'synthetic'),
                row.get('posted_date', datetime.now().strftime('%Y-%m-%d')),
                row.get('work_mode', ''),
                row.get('job_type', ''),
                row.get('experience_level', ''),
                row.get('description', ''),
                row.get('apply_url', ''),
                row.get('country', '')
            ))

    conn.executemany(
        """INSERT INTO jobs (title, company, location, skills, salary_min, salary_max, source, posted_date, work_mode, job_type, experience_level, description, apply_url, country)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows
    )
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    conn.close()
    print(f"[sqlite] Inserted {len(rows)} rows -> DB total: {total}")

# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    import importlib.util

    print("=" * 60)
    print("  BDA Week 1 & Task 1 – Real/Synthetic Data Loader")
    print("=" * 60)

    # Check for Kaggle CSV
    kaggle_csv = find_linkedin_csv()
    if kaggle_csv:
        csv_path = load_linkedin_dataset(kaggle_csv)
    else:
        print("\n[dataset] LinkedIn Kaggle CSV not found. Generating enhanced 5,000-job synthetic fallback...")
        csv_path = generate_enhanced_synthetic_dataset(5000)

    # Run Spark pipeline
    if SPARK_AVAILABLE:
        print("\n[spark] PySpark found – running Spark analytics pipeline...")
        try:
            run_spark_pipeline(csv_path)
        except Exception as e:
            print(f"[WARN] Spark run failed, continuing to SQLite import: {e}")
    else:
        print("\n[WARN] PySpark not installed. Skipping Spark pipeline.")

    # Always initialize DB and load data into SQLite
    sql_init = os.path.join(os.path.dirname(__file__), '..', 'sql', 'init_db.py')
    if os.path.exists(sql_init):
        spec = importlib.util.spec_from_file_location("init_db", sql_init)
        mod  = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.init_db()
        
    load_csv_to_sqlite(csv_path)

    print("\n[Done] Week 1 / Task 1 pipeline complete.")
