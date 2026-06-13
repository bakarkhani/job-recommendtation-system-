"""
Large-Scale Training Dataset Generator for MLlib
================================================
Generates thousands of realistic job-resume pairs for training the ML model.

Features:
- 5000+ synthetic job postings
- 5000+ synthetic resumes
- Paired relevance labels (relevant/irrelevant)
- Realistic job titles, companies, skills
- Different experience levels
- Various industry sectors

Usage:
    python spark_jobs/large_dataset_generator.py --size 5000 --output ./data/training_data.csv
"""

import csv
import random
import os
import sys
import argparse
from datetime import datetime, timedelta

# Job Titles
JOB_TITLES = [
    "Software Engineer", "Senior Software Engineer", "Principal Software Engineer",
    "Data Scientist", "Senior Data Scientist", "ML Engineer",
    "Data Engineer", "Senior Data Engineer", "Analytics Engineer",
    "DevOps Engineer", "Cloud Architect", "Solutions Architect",
    "Frontend Developer", "Backend Developer", "Full Stack Developer",
    "Product Manager", "Technical Lead", "Engineering Manager",
    "AI Researcher", "NLP Engineer", "Computer Vision Engineer",
    "QA Engineer", "Security Engineer", "Platform Engineer",
    "Database Administrator", "Systems Administrator", "Site Reliability Engineer",
]

# Companies
COMPANIES = [
    "Google", "Microsoft", "Amazon", "Apple", "Meta", "Tesla",
    "Netflix", "Airbnb", "Uber", "Stripe", "Shopify", "Slack",
    "GitHub", "Notion", "Discord", "Figma", "Canva", "Dropbox",
    "Spotify", "Twitter", "LinkedIn", "Adobe", "Salesforce", "Oracle",
    "IBM", "Intel", "Nvidia", "AMD", "Qualcomm", "Broadcom",
    "Databricks", "Palantir", "Scale AI", "OpenAI", "Anthropic", "Mistral",
]

# Skills (Tech)
TECH_SKILLS = [
    "Python", "Java", "C++", "C#", "Go", "Rust", "JavaScript", "TypeScript",
    "SQL", "NoSQL", "PostgreSQL", "MongoDB", "Redis", "Cassandra",
    "React", "Angular", "Vue", "Next.js", "Django", "FastAPI", "Flask",
    "AWS", "GCP", "Azure", "Kubernetes", "Docker", "Terraform",
    "Spark", "Hadoop", "Kafka", "Airflow", "DBT", "Luigi",
    "TensorFlow", "PyTorch", "Scikit-learn", "XGBoost", "LightGBM",
    "LangChain", "LangGraph", "OpenAI", "Hugging Face",
    "GraphQL", "REST", "gRPC", "WebSocket",
    "Git", "CI/CD", "Jenkins", "GitHub Actions", "GitLab CI",
    "Tableau", "Looker", "Power BI", "Metabase",
    "Kubernetes", "Docker", "Terraform", "Ansible",
]

# Soft Skills
SOFT_SKILLS = [
    "Leadership", "Communication", "Problem Solving", "Teamwork",
    "Project Management", "Mentoring", "Strategic Thinking",
    "Critical Thinking", "Collaboration", "Adaptability",
]

# Locations
LOCATIONS = [
    "Remote", "San Francisco", "New York", "London", "Toronto",
    "Berlin", "Singapore", "Tokyo", "Sydney", "Dubai",
    "Seattle", "Austin", "Denver", "Boston", "Chicago",
    "Los Angeles", "Vancouver", "Amsterdam", "Paris", "Bangalore",
]

# Education Levels
EDUCATION = ["High School", "Bachelor's", "Master's", "PhD", "Bootcamp"]

# Experience Levels
EXPERIENCE_LEVELS = ["Entry Level", "Mid-Level", "Senior", "Lead", "Principal"]

# Industries
INDUSTRIES = [
    "Technology", "Finance", "Healthcare", "E-commerce",
    "AI/ML", "Cloud Computing", "SaaS", "Startup",
    "Enterprise", "EdTech", "FinTech", "Gaming",
]


def generate_resume(idx):
    """Generate a synthetic resume."""
    title = random.choice(JOB_TITLES)
    exp_level = random.choice(EXPERIENCE_LEVELS)
    years_exp = {"Entry Level": random.randint(0, 2),
                 "Mid-Level": random.randint(3, 6),
                 "Senior": random.randint(7, 10),
                 "Lead": random.randint(10, 15),
                 "Principal": random.randint(15, 25)}[exp_level]
    
    num_skills = random.randint(5, 15)
    skills = ", ".join(random.sample(TECH_SKILLS, num_skills))
    
    num_soft = random.randint(2, 5)
    soft_skills = ", ".join(random.sample(SOFT_SKILLS, num_soft))
    
    education = random.choice(EDUCATION)
    
    resume_text = f"""
    Professional Title: {title}
    Experience Level: {exp_level}
    Years of Experience: {years_exp}
    
    Technical Skills: {skills}
    Soft Skills: {soft_skills}
    
    Education: {education}
    
    Summary: Experienced {title} with {years_exp} years in the industry.
    Seeking new opportunities in {random.choice(INDUSTRIES)}.
    """
    
    return resume_text.strip(), skills, years_exp, title


def generate_job(idx):
    """Generate a synthetic job posting."""
    title = random.choice(JOB_TITLES)
    company = random.choice(COMPANIES)
    location = random.choice(LOCATIONS)
    
    min_salary = random.randint(60, 200)
    max_salary = min_salary + random.randint(20, 100)
    
    num_skills = random.randint(4, 12)
    required_skills = ", ".join(random.sample(TECH_SKILLS, num_skills))
    
    years_required = random.randint(0, 15)
    education = random.choice(EDUCATION)
    industry = random.choice(INDUSTRIES)
    
    job_description = f"""
    Job Title: {title}
    Company: {company}
    Location: {location}
    Salary: ${min_salary}K - ${max_salary}K
    
    Required Skills: {required_skills}
    Years of Experience Required: {years_required}
    Education: {education}
    Industry: {industry}
    
    We are looking for a talented {title} to join our {industry} team.
    You will work with cutting-edge technologies and collaborate with a talented team.
    """
    
    return job_description.strip(), required_skills, years_required, title, industry


def calculate_relevance(resume_skills, resume_years, resume_title, job_skills, job_years, job_title):
    """
    Calculate if resume is relevant to job (0 or 1).
    
    Scoring:
    - Skill overlap (40 points): each matching skill
    - Experience (30 points): years match
    - Title similarity (30 points): job title match
    """
    
    resume_skill_set = set([s.strip() for s in resume_skills.split(",")])
    job_skill_set = set([s.strip() for s in job_skills.split(",")])
    
    # Skill overlap
    skill_overlap = len(resume_skill_set & job_skill_set) / max(len(job_skill_set), 1)
    skill_score = skill_overlap * 40
    
    # Experience match
    exp_diff = abs(resume_years - job_years)
    exp_score = max(0, (5 - exp_diff) / 5 * 30)  # Within 5 years = good
    
    # Title similarity
    title_score = 30 if resume_title.lower() == job_title.lower() else 15 if any(
        word in job_title.lower() for word in resume_title.lower().split()
    ) else 0
    
    total_score = skill_score + exp_score + title_score
    
    # Binary classification: relevant if score > 50
    is_relevant = 1 if total_score > 50 else 0
    
    return is_relevant


def generate_training_data(num_pairs=5000, output_file=None):
    """Generate large training dataset."""
    
    if output_file is None:
        output_file = os.path.join(os.path.dirname(__file__), '..', 'data', 'training_data_large.csv')
    
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    
    print(f"\n{'='*70}")
    print(f"  Large-Scale Training Data Generator")
    print(f"{'='*70}")
    print(f"\nGenerating {num_pairs} job-resume pairs...\n")
    
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['resume_text', 'job_description', 'is_relevant', 'skills_match', 'years_match', 'title_match'])
        
        generated = 0
        relevant_count = 0
        
        for i in range(num_pairs):
            if (i + 1) % 500 == 0:
                print(f"  Generated {i + 1}/{num_pairs} pairs...")
            
            # Generate resume and job
            resume_text, resume_skills, resume_years, resume_title = generate_resume(i)
            job_text, job_skills, job_years, job_title, industry = generate_job(i)
            
            # Calculate relevance
            is_relevant = calculate_relevance(resume_skills, resume_years, resume_title, job_skills, job_years, job_title)
            
            # Count relevant
            if is_relevant:
                relevant_count += 1
            
            # Write row
            writer.writerow([
                resume_text.replace('\n', ' '),
                job_text.replace('\n', ' '),
                is_relevant,
                len(set(resume_skills.split(',')) & set(job_skills.split(','))),
                abs(resume_years - job_years),
                1 if resume_title.lower() == job_title.lower() else 0,
            ])
            
            generated += 1
    
    print(f"\n{'='*70}")
    print(f"  Training Data Generated")
    print(f"{'='*70}")
    print(f"\n✓ Total pairs: {generated}")
    print(f"✓ Relevant matches: {relevant_count} ({100*relevant_count/generated:.1f}%)")
    print(f"✓ Non-relevant: {generated - relevant_count} ({100*(generated-relevant_count)/generated:.1f}%)")
    print(f"✓ Output file: {output_file}")
    print(f"\nFile size: {os.path.getsize(output_file) / (1024*1024):.1f} MB")
    print(f"\n{'='*70}\n")
    
    return output_file


def generate_enhanced_dataset(count=5000, output_file=None):
    """
    Generate a CSV dataset of enhanced synthetic jobs with realistic
    distributions (work mode, salary by role, experience mix, etc.).

    Output columns match the jobs table schema for direct DB import.

    Usage:
        python spark_jobs/large_dataset_generator.py --enhanced --count 5000
    """
    if output_file is None:
        output_file = os.path.join(os.path.dirname(__file__), '..', 'data', 'jobs_dataset_enhanced.csv')

    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
    from ai_agents.kaggle_loader import generate_enhanced_synthetic_jobs

    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    print(f"Generating {count} enhanced synthetic jobs...")
    jobs = generate_enhanced_synthetic_jobs(count)

    fieldnames = [
        "id", "title", "company", "location", "skills", "salary_min", "salary_max",
        "source", "posted_date", "work_mode", "job_type", "experience_level",
        "description", "apply_url", "country",
    ]

    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for job in jobs:
            row = {k: job.get(k, "") for k in fieldnames}
            if isinstance(row["skills"], list):
                row["skills"] = ", ".join(row["skills"])
            writer.writerow(row)

    print(f"Generated {count} jobs -> {output_file}")
    print(f"File size: {os.path.getsize(output_file) / (1024*1024):.1f} MB")
    return output_file


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate large training dataset")
    parser.add_argument("--size", type=int, default=5000, help="Number of training pairs")
    parser.add_argument("--output", type=str, default=None, help="Output CSV file path")
    parser.add_argument("--enhanced", action="store_true", help="Generate enhanced synthetic jobs CSV")
    parser.add_argument("--count", type=int, default=5000, help="Number of enhanced jobs to generate")
    
    args = parser.parse_args()

    if args.enhanced:
        generate_enhanced_dataset(count=args.count, output_file=args.output)
    else:
        output_path = generate_training_data(num_pairs=args.size, output_file=args.output)
        print(f"\nReady for ML training! Use: python spark_jobs/mllib_classification.py --train --data {output_path}")
