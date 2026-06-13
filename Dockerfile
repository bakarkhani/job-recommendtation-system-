# Use Python 3.11 slim bookworm as base image for stability
FROM python:3.11-slim-bookworm

# Set working directory to /app
WORKDIR /app

# Install system dependencies for Java (Spark), OpenCV, and OCR
RUN apt-get update && apt-get install -y --no-install-recommends \
    default-jre-headless \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Set Java Home for PySpark
ENV JAVA_HOME=/usr/lib/jvm/default-java
ENV PATH=$JAVA_HOME/bin:$PATH

# Copy requirements file first to leverage Docker cache
COPY requirements.txt .

# Install python packages
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy all project files into /app
COPY . .

# Create necessary directories
RUN mkdir -p /app/data/uploads /app/sql

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV FLASK_APP=app/app.py
ENV PYTHONPATH=/app

# Expose API port
EXPOSE 5000

# Command to start the application
CMD ["python", "app/app.py"]
