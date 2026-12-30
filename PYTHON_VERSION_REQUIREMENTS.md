# Python Version Notes

## TL;DR

**Use Python 3.11 or 3.12.** 

The backend has dependencies (`numpy`, `opencv`, `onnxruntime`, `tensorflow`) that only ship pre-built wheels for Python 3.11–3.14 on Windows. Python 3.15 (released Oct 2024) is too new — most scientific packages don't have wheels for it yet.

---

## The Problem with Python 3.15 on Windows

| Package | Status on 3.15 | Why It Breaks |
|---------|----------------|---------------|
| `numpy` | No wheel | Meson build needs Visual Studio C++ compiler |
| `opencv-python` | No wheel | Same — needs MSVC to build from source |
| `onnxruntime` | No wheel | Only publishes for 3.11–3.14 |
| `tensorflow` | No wheel | Official support ends at 3.14 |
| `crepe` | Works if onnxruntime works | Depends on onnxruntime |

**Error you'll see:** `ERROR: Could not find a version that satisfies the requirement opencv-python==4.10.0` or Meson build errors about missing `cl.exe`.

---

## Recommended Setup

### Option 1: Docker (Easiest, Zero Config)

```bash
docker-compose up -d --build
```

Runs everything in Linux containers with all compilers pre-installed. Works on any host Python version.

### Option 2: Python 3.11 or 3.12 (Recommended for Local Dev)

```bash
# Install Python 3.11 or 3.12 from python.org
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r backend/requirements.txt
```

Python 3.11/3.12 have wheels for everything. Install is fast and reliable.

### Option 3: Python 3.15 + Visual Studio Build Tools

If you *must* use 3.15:

1. Download [Visual Studio Build Tools](https://visualstudio.microsoft.com/downloads/#build-tools-for-visual-studio-2022)
2. Install with **"Desktop development with C++"** workload (includes MSVC, Windows SDK)
3. Restart terminal
4. `pip install -r backend/requirements.txt`

---

## Minimal Requirements for Python 3.15 (No Compiler)

If you can't install VS Build Tools, use this stripped-down requirements file. Drops CREPE/TensorFlow, uses `basic-pitch` + `opencv-python-headless`:

```txt
# Core
fastapi==0.115.0
uvicorn[standard]==0.32.0
pydantic==2.9.2
pydantic-settings==2.5.2
python-multipart==0.0.12
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-dotenv==1.0.1

# Database
sqlalchemy==2.0.34
alembic==1.13.2
asyncpg==0.29.0
psycopg2-binary==2.9.9

# Task Queue
celery==5.4.0
redis==5.0.8
flower==2.0.1

# Storage
boto3==1.35.10
minio==7.2.10

# Audio Processing (basic-pitch only)
librosa==0.10.2
soundfile==0.12.1
basic-pitch==0.2.0

# Music Notation
music21==9.3.0

# Image Processing (headless = no GUI deps)
opencv-python-headless==4.11.0.86
numpy==2.0.0
pymupdf==1.24.7
pillow==10.4.0

# Observability
structlog==24.1.0
prometheus-client==0.19.0
sentry-sdk==1.45.0

# Testing
pytest==8.3.3
pytest-asyncio==0.23.7
pytest-cov==4.1.0
httpx==0.27.2

# Development
ruff==0.5.7
mypy==1.11.2
pre-commit==3.8.0
```

**Trade-offs with minimal setup:**
- Audio transcription uses `basic-pitch` only (no CREPE)
- `opencv-python-headless` lacks some GUI codecs (fine for server-side)
- `numpy 2.x` may have minor API differences vs 1.26.x

---

## Quick Test

```bash
python -c "import cv2, numpy, librosa, music21, onnxruntime; print('All good')"
```

If that prints "All good" without errors, you're set.

---

## Why Not Just Fix the Wheels?

It's not our call. The scientific Python ecosystem (NumPy, SciPy, TensorFlow, ONNX Runtime) follows CPython's release cycle. They typically add support for the new Python version 3-6 months after release. Python 3.15 came out October 2024; wheels started appearing around February 2025.

Until then, **use Docker or Python 3.11/3.12**. It's not worth fighting the toolchain.