# ── ClientIQ API — Dockerfile ────────────────────────────────────────────────
# FastAPI backend + static frontend, served from a single container.
# Built for the "clientiq-api" service in docker-compose.yml.

FROM python:3.11-slim

# System deps:
#   - build-essential: needed to build some Python wheels (torch/transformers deps)
#   - curl: used by the docker-compose healthcheck
#   - default-libmysqlclient-dev + pkg-config: needed by pymysql/aiomysql wheels on slim images
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    default-libmysqlclient-dev \
    default-mysql-client \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first (separate layer -> cached unless requirements.txt changes)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip

# torch's default PyPI wheel bundles CUDA/GPU support (~780MB) which this container
# never uses (no GPU access, no local inference beyond CPU embeddings). Installing the
# CPU-only build from PyTorch's own index instead cuts that single download to ~200MB
# and skips ~8 unneeded nvidia-*-cu12 packages, which is what was timing out before.
RUN pip install --no-cache-dir --timeout 120 --retries 15 \
    torch==2.3.0 --index-url https://download.pytorch.org/whl/cpu

# Now the rest of requirements.txt (pip will see torch==2.3.0 already satisfied and skip it)
RUN pip install --no-cache-dir --timeout 120 --retries 15 -r requirements.txt

# Now copy the rest of the app
COPY . .

# Make "backend" importable as a package (main.py uses "from backend.xxx import ...")
RUN pip install --no-cache-dir -e .

# Dirs referenced by the app / mounted as volumes in docker-compose.yml
RUN mkdir -p /app/models /app/logs

EXPOSE 8000

# main.py exposes `app` at backend/api/main.py -> backend.api.main:app
CMD ["uvicorn", "backend.api.main:app", "--host", "0.0.0.0", "--port", "8000"]