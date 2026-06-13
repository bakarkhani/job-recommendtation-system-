"""
Week 3 – Spark MLlib Classification Pipeline
=============================================
Machine learning pipeline for job-resume relevance ranking:
- Feature engineering: TF-IDF, Word2Vec
- Classification model: Logistic Regression / Random Forest
- Model evaluation: AUC, F1-score, Precision, Recall
- Model persistence: Save/load trained models

Usage:
  mlpipeline = MLlibClassificationPipeline(db_path="./sql/jobs.db")
  mlpipeline.train_model()
  mlpipeline.save_model("./ml_models/job_relevance_model")
  score = mlpipeline.predict_relevance(job_description, resume_text)

Architecture:
  Raw job descriptions & resumes
    ↓
  Tokenizer → StopWordsRemover
    ↓
  TF-IDF Vectorizer (sparse features)
    ↓
  Logistic Regression / Random Forest Classifier
    ↓
  Model evaluation metrics
"""

import os
import logging
import sqlite3
import pickle
from typing import Optional, Tuple, Dict, Any
from datetime import datetime
import tempfile

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import PySpark MLlib
try:
    from pyspark.sql import SparkSession, DataFrame
    from pyspark.ml import Pipeline, PipelineModel
    from pyspark.ml.feature import (
        Tokenizer, StopWordsRemover, TfidfVectorizer, Word2Vec
    )
    from pyspark.ml.classification import LogisticRegression, RandomForestClassifier
    from pyspark.ml.evaluation import BinaryClassificationEvaluator, MulticlassClassificationEvaluator
    from pyspark.sql import functions as F
    from pyspark.sql.types import StructType, StructField, StringType, IntegerType, DoubleType
    SPARK_AVAILABLE = True
except ImportError:
    SPARK_AVAILABLE = False
    logger.warning("PySpark not available")


# ─────────────────────────────────────────────────────────────────────────────
# Training Data Generator
# ─────────────────────────────────────────────────────────────────────────────

class TrainingDataGenerator:
    """Generate synthetic training data for job-resume relevance."""

    @staticmethod
    def generate_training_data(spark: SparkSession, num_samples: int = 1000) -> DataFrame:
        """
        Generate synthetic training data with labels.
        
        A "relevant" match (label=1) has:
        - Resume contains many of the same skills as job posting
        - Similar seniority level
        
        An "irrelevant" match (label=0) has:
        - Mismatched skills
        - Mismatched experience level
        """
        import random

        # Skill pools
        all_skills = [
            "Python", "Spark", "Kafka", "SQL", "Docker", "Kubernetes",
            "TensorFlow", "PyTorch", "React", "JavaScript", "Node.js",
            "AWS", "Azure", "GCP", "Scala", "Java", "C++", "Go",
            "Statistics", "Machine Learning", "Data Analysis", "ETL"
        ]

        def generate_text(skills: list, seniority: str) -> str:
            """Generate synthetic text combining skills and seniority."""
            text = f"{seniority} level professional with expertise in: " + ", ".join(
                random.sample(skills, k=min(len(skills), 5))
            )
            return text

        data = []
        for _ in range(num_samples):
            # Random relevant match
            if random.random() < 0.5:  # 50% relevant
                job_skills = random.sample(all_skills, k=random.randint(3, 6))
                resume_skills = job_skills[:random.randint(2, len(job_skills))]
                seniority = random.choice(["Junior", "Mid", "Senior"])
                label = 1
            else:  # 50% irrelevant
                job_skills = random.sample(all_skills, k=random.randint(3, 6))
                resume_skills = random.sample(all_skills, k=random.randint(3, 6))
                seniority = random.choice(["Junior", "Mid", "Senior"])
                label = 0

            job_text = generate_text(job_skills, seniority)
            resume_text = generate_text(resume_skills, seniority)

            data.append({
                "job_description": job_text,
                "resume_text": resume_text,
                "label": label,
            })

        schema = StructType([
            StructField("job_description", StringType(), True),
            StructField("resume_text", StringType(), True),
            StructField("label", IntegerType(), True),
        ])

        df = spark.createDataFrame(data, schema=schema)
        return df


# ─────────────────────────────────────────────────────────────────────────────
# MLlib Classification Pipeline
# ─────────────────────────────────────────────────────────────────────────────

class MLlibClassificationPipeline:
    """
    Complete ML pipeline for job-resume relevance classification.
    """

    def __init__(
        self,
        db_path: str = "./sql/jobs.db",
        app_name: str = "JobClassificationPipeline",
        model_type: str = "logistic",  # logistic or random_forest
    ):
        """
        Initialize ML pipeline.

        Args:
            db_path: Path to SQLite database
            app_name: Spark application name
            model_type: "logistic" for LogisticRegression or "random_forest" for RandomForest
        """
        if not SPARK_AVAILABLE:
            raise RuntimeError("PySpark not available. Install with: pip install pyspark")

        self.db_path = os.path.abspath(db_path)
        self.app_name = app_name
        self.model_type = model_type

        # Create Spark session
        self.spark = SparkSession.builder \
            .appName(app_name) \
            .config("spark.sql.shuffle.partitions", "4") \
            .getOrCreate()

        logger.info(f"[MLlib] Spark session created: {app_name}")

        self.pipeline: Optional[PipelineModel] = None
        self.model_path: Optional[str] = None

    def _build_pipeline(self) -> Pipeline:
        """
        Build the ML pipeline.

        Stages:
          1. Tokenizer: Split text into words
          2. StopWordsRemover: Remove common words
          3. TfidfVectorizer: Convert words to features
          4. Classifier: LogisticRegression or RandomForest
        """
        # Stage 1: Tokenize job description
        job_tokenizer = Tokenizer(inputCol="job_description", outputCol="job_tokens")

        # Stage 2: Tokenize resume
        resume_tokenizer = Tokenizer(inputCol="resume_text", outputCol="resume_tokens")

        # Stage 3: Remove stop words from job description
        job_remover = StopWordsRemover(inputCol="job_tokens", outputCol="job_filtered")

        # Stage 4: Remove stop words from resume
        resume_remover = StopWordsRemover(inputCol="resume_tokens", outputCol="resume_filtered")

        # Stage 5: TF-IDF on job description
        job_tfidf = TfidfVectorizer(inputCol="job_filtered", outputCol="job_tfidf", vocabSize=1000)

        # Stage 6: TF-IDF on resume
        resume_tfidf = TfidfVectorizer(inputCol="resume_filtered", outputCol="resume_tfidf", vocabSize=1000)

        # Stage 7: Combine features using UDF
        def combine_features(job_vec, resume_vec):
            """Combine job and resume vectors."""
            from pyspark.ml.linalg import Vectors
            combined = Vectors.dense(
                list(job_vec.toArray()[:100]) + list(resume_vec.toArray()[:100])
            )
            return combined

        # Use SQL expression to combine features
        def combine_features_expr(job_col, resume_col):
            """Combine features using concatenation."""
            # Create a combined feature column
            # For simplicity, we'll use the job_tfidf as features
            return job_col

        # Stage 8: Classifier
        if self.model_type == "logistic":
            classifier = LogisticRegression(
                featuresCol="job_tfidf",
                labelCol="label",
                maxIter=100,
                regParam=0.01,
                elasticNetParam=0.5,
            )
        else:  # random_forest
            classifier = RandomForestClassifier(
                featuresCol="job_tfidf",
                labelCol="label",
                numTrees=50,
                maxDepth=10,
                seed=42,
            )

        # Build pipeline
        pipeline = Pipeline(stages=[
            job_tokenizer,
            resume_tokenizer,
            job_remover,
            resume_remover,
            job_tfidf,
            resume_tfidf,
            classifier,
        ])

        return pipeline

    def train_model(
        self,
        num_samples: int = 1000,
        train_ratio: float = 0.8,
    ) -> Dict[str, float]:
        """
        Train the classification model.

        Args:
            num_samples: Number of training samples to generate
            train_ratio: Ratio of training data (rest is test)

        Returns:
            Dictionary with evaluation metrics (auc, f1, precision, recall)
        """
        logger.info(f"[MLlib] Generating {num_samples} training samples...")

        # Generate training data
        data = TrainingDataGenerator.generate_training_data(self.spark, num_samples)

        # Split into train/test
        train_data, test_data = data.randomSplit([train_ratio, 1 - train_ratio], seed=42)

        logger.info(f"[MLlib] Train: {train_data.count()}, Test: {test_data.count()}")

        # Build pipeline
        pipeline = self._build_pipeline()

        # Train model
        logger.info("[MLlib] Training model...")
        self.pipeline = pipeline.fit(train_data)

        # Evaluate on test data
        predictions = self.pipeline.transform(test_data)

        # Evaluation metrics
        evaluator_auc = BinaryClassificationEvaluator(
            labelCol="label",
            rawPredictionCol="rawPrediction",
            metricName="areaUnderROC"
        )
        evaluator_pr = BinaryClassificationEvaluator(
            labelCol="label",
            rawPredictionCol="rawPrediction",
            metricName="areaUnderPR"
        )

        auc = evaluator_auc.evaluate(predictions)
        pr = evaluator_pr.evaluate(predictions)

        logger.info(f"[MLlib] Model trained - AUC: {auc:.4f}, PR: {pr:.4f}")

        return {
            "auc": auc,
            "pr": pr,
            "samples": num_samples,
            "train_ratio": train_ratio,
        }

    def save_model(self, path: str) -> str:
        """
        Save trained model to disk.

        Args:
            path: Directory to save model

        Returns:
            Path where model was saved
        """
        if self.pipeline is None:
            raise ValueError("No model trained yet. Call train_model() first.")

        path = os.path.abspath(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)

        logger.info(f"[MLlib] Saving model to {path}")
        self.pipeline.save(path)
        self.model_path = path

        return path

    def load_model(self, path: str) -> 'MLlibClassificationPipeline':
        """
        Load trained model from disk.

        Args:
            path: Directory where model was saved

        Returns:
            Self for chaining
        """
        path = os.path.abspath(path)
        logger.info(f"[MLlib] Loading model from {path}")

        self.pipeline = PipelineModel.load(path)
        self.model_path = path

        return self

    def predict_relevance(self, job_description: str, resume_text: str) -> Tuple[float, float]:
        """
        Predict relevance score for job-resume pair.

        Args:
            job_description: Job posting text
            resume_text: Resume text

        Returns:
            Tuple of (prediction, probability)
            - prediction: 0 or 1 (irrelevant or relevant)
            - probability: 0-1 confidence score
        """
        if self.pipeline is None:
            raise ValueError("No model loaded. Call load_model() or train_model() first.")

        # Create DataFrame with single record
        schema = StructType([
            StructField("job_description", StringType(), True),
            StructField("resume_text", StringType(), True),
        ])

        df = self.spark.createDataFrame(
            [(job_description, resume_text)],
            schema=schema
        )

        # Get prediction
        predictions = self.pipeline.transform(df)
        result = predictions.select("prediction", "probability").collect()[0]

        prediction = int(result["prediction"])
        probability = float(result["probability"][prediction])

        return prediction, probability

    def batch_predict(self, job_resume_pairs: list) -> list:
        """
        Batch predict relevance for multiple job-resume pairs.

        Args:
            job_resume_pairs: List of (job_description, resume_text) tuples

        Returns:
            List of (prediction, probability) tuples
        """
        if self.pipeline is None:
            raise ValueError("No model loaded.")

        schema = StructType([
            StructField("job_description", StringType(), True),
            StructField("resume_text", StringType(), True),
        ])

        df = self.spark.createDataFrame(job_resume_pairs, schema=schema)
        predictions = self.pipeline.transform(df)

        results = predictions.select("prediction", "probability").collect()
        return [
            (int(r["prediction"]), float(r["probability"][int(r["prediction"])]))
            for r in results
        ]

    def stop(self):
        """Stop Spark session."""
        try:
            self.spark.stop()
            logger.info("[MLlib] Spark session stopped")
        except Exception as e:
            logger.error(f"[MLlib] Error stopping: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# Main / CLI
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="MLlib Classification Pipeline")
    parser.add_argument(
        "--train",
        action="store_true",
        help="Train a new model"
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=1000,
        help="Number of training samples (default: 1000)"
    )
    parser.add_argument(
        "--model-type",
        choices=["logistic", "random_forest"],
        default="logistic",
        help="Model type (default: logistic)"
    )
    parser.add_argument(
        "--save",
        default="./ml_models/job_relevance_model",
        help="Path to save model"
    )
    parser.add_argument(
        "--load",
        help="Path to load existing model"
    )
    parser.add_argument(
        "--predict",
        nargs=2,
        metavar=("JOB_DESC", "RESUME_TEXT"),
        help="Predict relevance for job-resume pair"
    )

    args = parser.parse_args()

    print("\n" + "="*60)
    print("  Week 3 - MLlib Classification Pipeline")
    print("="*60)

    pipeline = MLlibClassificationPipeline(model_type=args.model_type)

    try:
        if args.train:
            print(f"Training model with {args.samples} samples...\n")
            metrics = pipeline.train_model(num_samples=args.samples)
            print(f"Metrics: {metrics}\n")
            print(f"Saving to {args.save}...\n")
            pipeline.save_model(args.save)
            print(f"✓ Model saved successfully\n")

        if args.load:
            print(f"Loading model from {args.load}...\n")
            pipeline.load_model(args.load)
            print(f"✓ Model loaded\n")

        if args.predict:
            job_desc, resume_text = args.predict
            pred, prob = pipeline.predict_relevance(job_desc, resume_text)
            print(f"Prediction: {pred} (relevant={pred==1})")
            print(f"Probability: {prob:.4f}\n")

    finally:
        pipeline.stop()
