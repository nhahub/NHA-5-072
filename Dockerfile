FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8080 \
    ENVIRONMENT=production \
    LLM_PROVIDER=offline

WORKDIR /app

# Install minimal system dependencies for scientific & vector wheels
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install runtime Python dependencies and atlas-aqar package from pyproject.toml
COPY . .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir .

# Pre-build ChromaDB vector index into the container image for instant cold starts
RUN python scripts/ingest_data.py

EXPOSE 8080 8000 8501

CMD ["sh", "-c", "uvicorn src.api.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]
