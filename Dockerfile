FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py audit.py ./
ENV JOBS_DIR=/tmp/audit-jobs
# Render PORT env var-e bind korte hoy; local-e default 10000
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-10000}"]
