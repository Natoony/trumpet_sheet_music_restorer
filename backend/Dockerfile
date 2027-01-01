# Build from the repository root: docker build -f backend/Dockerfile .
FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    libsndfile1 \
    musescore3 \
    && rm -rf /var/lib/apt/lists/*

# MuseScore engraves without a screen.
ENV QT_QPA_PLATFORM=offscreen

WORKDIR /srv/backend

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt oemer

# The scan code lives one level above the API.
COPY restore_score.py score_builder.py instruments.py instruments.json _oemer_runner.py _copista_runner.py oemer_patches.py onnx_fix.py stop_with_parent.py /srv/
COPY backend/ .

EXPOSE 8000

# Migrations come first: the app creates missing tables when it starts, but never changes existing ones.
# Only nginx can reach this port, so its client address headers can be trusted.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips '*'"]
