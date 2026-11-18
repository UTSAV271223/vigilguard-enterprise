# ==========================================
# Stage 1: Build & Compile Dependencies
# ==========================================
FROM python:3.11-slim AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --no-cache-dir --user -r requirements.txt

# ==========================================
# Stage 2: Minimal Production Runtime Image
# ==========================================
FROM python:3.11-slim AS runner

WORKDIR /app

# Copy installed python dependencies from builder stage
COPY --from=builder /root/.local /root/.local
COPY --from=builder /app/requirements.txt .

# Copy application source code and ML models/artifacts
COPY gateway/ ./gateway/
COPY consumers/ ./consumers/
COPY ml/ ./ml/
COPY database/ ./database/
COPY schemas.py ./

ENV PATH=/root/.local/bin:$PATH
ENV PYTHONUNBUFFERED=1
ENV OMP_NUM_THREADS=1
ENV MKL_NUM_THREADS=1

EXPOSE 8001

CMD ["uvicorn", "gateway.main:app", "--host", "0.0.0.0", "--port", "8001"]