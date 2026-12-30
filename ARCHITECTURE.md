# Architecture Notes

## High-Level

```
┌─────────────┐     HTTPS/WSS      ┌──────────────────┐
│   React PWA │ ◄─────────────────► │   FastAPI API    │
│  (TypeScript)│   REST + WebSocket  │   (Python 3.11+) │
└─────────────┘                     └────────┬─────────┘
                                              │
                    ┌─────────────────────────┼─────────────────────────┐
                    ▼                         ▼                         ▼
            ┌───────────────┐          ┌───────────────┐         ┌───────────────┐
            │  Celery       │          │  PostgreSQL   │         │  S3 / Local   │
            │  Workers      │          │  (Users, Jobs,│         │  File Storage │
            │  (Redis)      │          │  Corrections) │         │  (Input/Out)  │
            └───────┬───────┘          └───────────────┘         └───────────────┘
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
┌─────────────┐ ┌─────────┐ ┌──────────────┐
│ Image       │ │ Audio   │ │ Hybrid       │
│ Pipeline    │ │ Pipeline│ │ Fusion       │
│ (existing)  │ │ (new)   │ │ (future)     │
└─────────────┘ └─────────┘ └──────────────┘
        │           │
        └─────┬─────┘
              ▼
       ┌─────────────┐
       │  music21    │  ← Unified score reconstruction
       │  Rebuilder  │     (range check, transpose, heal)
       └──────┬──────┘
              ▼
       ┌─────────────┐
       │  MuseScore  │  ← Vector PDF engraving
       │  CLI        │
       └─────────────┘
```

## Backend Structure

```
backend/
├── app/
│   ├── main.py                 # FastAPI entrypoint
│   ├── config.py               # Pydantic Settings
│   ├── database.py             # SQLAlchemy + async session
│   ├── models/                 # ORM models
│   │   ├── user.py             # User, APIKey, RefreshToken, SubscriptionTier
│   │   └── job.py              # Job, JobStatus, JobType, Correction
│   ├── schemas/                # Pydantic request/response
│   │   ├── job.py              # ImageProcessingOptions, AudioProcessingOptions, etc.
│   │   ├── user.py             # UserCreate, Token, APIKeyResponse, etc.
│   │   └── audio.py            # AudioSegment, OnsetInfo, TranscriptionResult
│   ├── api/
│   │   └── v1/
│   │       ├── auth.py         # /auth routes
│   │       ├── jobs.py         # /jobs routes + WebSocket
│   │       ├── users.py        # /users routes
│   │       └── library.py      # /library routes
│   ├── api/deps.py             # FastAPI dependencies (auth, DB, rate limit)
│   ├── workers/
│   │   ├── celery_app.py       # Celery config
│   │   ├── image_tasks.py      # process_image_job
│   │   ├── audio_tasks.py      # process_audio_job
│   │   └── engrave_tasks.py    # engrave_pdf_task
│   ├── pipelines/
│   │   ├── image_pipeline.py   # wraps restore_trumpet_score.py
│   │   ├── audio_pipeline.py   # transcription → MusicXML → rebuild
│   │   └── score_rebuilder.py  # shared music21 logic
│   ├── audio/
│   │   ├── transcription.py    # CREPE + Basic Pitch + onset detection
│   │   └── quantization.py     # rhythm quantization + MusicXML gen
│   └── utils/
│       ├── auth.py             # password hashing, JWT, tokens
│       ├── storage.py          # S3/local abstraction
│       └── logging.py          # structlog config
├── requirements.txt
├── pyproject.toml
├── Dockerfile
└── alembic.ini + migrations/
```

## Frontend Structure

```
frontend/
├── src/
│   ├── main.tsx                # entry + providers
│   ├── App.tsx                 # routes + protected routes
│   ├── pages/                  # route-level components
│   │   ├── Home.tsx
│   │   ├── Upload.tsx          # drag-drop, camera, mic
│   │   ├── JobStatus.tsx       # WebSocket progress
│   │   ├── Result.tsx          # PDF viewer, comparison slider
│   │   ├── Library.tsx         # folders, search, tags
│   │   ├── Login.tsx / Register.tsx / Settings.tsx
│   ├── components/
│   │   ├── ui/                 # Button, Input, Card, Badge, Progress
│   │   ├── upload/             # Dropzone, CameraInput, MicInput
│   │   ├── job/                # ProgressRing, StepTimeline, LogStream
│   │   ├── result/             # PDFViewer, ComparisonSlider, ShareCard
│   │   └── layout/             # Header, Footer
│   ├── hooks/
│   │   ├── useJob.ts           # useJobList, useJobDetail, useJobWebSocket
│   │   ├── useAudioRecorder.ts # MediaRecorder wrapper
│   │   └── useAuth.ts          # auth state + route protection
│   ├── lib/
│   │   ├── api.ts              # Axios client + types
│   │   ├── websocket.ts        # Reconnecting WebSocket manager
│   │   └── utils.ts            # cn, formatters, download helpers
│   ├── store/
│   │   ├── authStore.ts        # Zustand: user, tokens, subscription
│   │   └── jobStore.ts         # Zustand: currentJob, history, progress
│   └── styles/globals.css      # Tailwind + custom design system
├── package.json
├── vite.config.ts              # PWA plugin, proxy config
├── tailwind.config.ts          # custom colors, fonts, animations
└── Dockerfile + nginx.conf
```

## Data Flow: Audio Transcription

```
Audio Input (file/mic)
       │
       ▼
┌──────────────────┐
│  Preprocessing   │  →  Resample 16kHz mono, normalize, VAD trim silence
│  (librosa/ffmpeg)│
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Pitch Detection │  →  CREPE (ONNX) or Basic Pitch (TF) → frame-level Hz + confidence
│  (CREPE-tiny)    │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Onset Detection │  →  Spectral flux + phase deviation → onset frames
│  (librosa)       │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Note Segmentation│ →  Group frames between onsets, median pitch per note
│                  │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Quantization    │  →  Tempo estimation (librosa), snap to grid, infer time sig
│  (music21)       │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  MusicXML Build  │  →  music21 stream → measures, beams, articulations
│  (shared)        │
└────────┬─────────┘
         │
         ▼
    (merge with image pipeline output if hybrid)
         │
         ▼
    MuseScore → PDF
```

## Key Technical Decisions

| Decision | Rationale |
|----------|-----------|
| **FastAPI + Celery** | Async I/O for uploads, long-running ML tasks, horizontal scaling |
| **CREPE-tiny ONNX** | 6MB model, ~15ms/frame on CPU, better than YIN/autocorr for polyphony |
| **Basic Pitch fallback** | TF model handles chords/ensemble better; optional heavier dep |
| **music21 for both** | Single source of truth for notation logic (range, transpose, beaming) |
| **WebSocket + polling fallback** | Real-time UX, works behind proxies/load balancers |
| **PWA with Service Worker** | Installable on iOS/Android, offline queue for uploads |
| **PostgreSQL + JSONB** | Structured user data + flexible job metadata |
| **S3-compatible storage** | Local MinIO for dev, R2/S3 for prod — same code |

## Security & Compliance

- JWT access tokens (15m) + refresh tokens (30d, rotating)
- Rate limiting: 10 uploads/min, 100/day free tier
- Signed URLs for file access (1hr TTL)
- GDPR: export/delete endpoints, no PII in logs
- Audio files auto-deleted after processing (configurable retention)

## Observability

- Structured JSON logs (structlog)
- Prometheus metrics: job duration, queue depth, error rates
- Sentry for exceptions
- Health checks: `/healthz` (DB, Redis, storage, MuseScore)