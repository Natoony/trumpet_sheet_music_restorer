# Trumpet Sheet Music Restorer

> Turn a messy scan, a recording, or a hummed melody into a clean B♭ trumpet part you can actually sight-read.

---

## What This Does

You know the drill: you find a piece you want to play, but the only sheet music available is a blurry photo, a tilted scan, or a recording. Maybe the page is torn, the key signature got cut off, or the rhythm is messy.

This tool takes **any** of those inputs and gives you:
- A **print-ready PDF** engraved by MuseScore (vector, not bitmap)
- An **editable MusicXML** file you can open in MuseScore, Dorico, Sibelius, whatever
- Proper B♭ transposition, range checking (F#3–G6), cutoff measure healing

### Input Modes

| Mode | What It Handles |
|------|-----------------|
| **Image/PDF** | Photos, scans, multi-page PDFs — perspective correction, deskewing, torn edges, blur removal |
| **Audio File** | MP3, WAV, FLAC, OGG — CREPE pitch detection + rhythm quantization |
| **Microphone** | Record live in the browser — real-time pitch tracking |
| **Camera** | Snap a photo directly — grid overlay, auto-flash |

---

## Quick Start

### Option 1: Docker (easiest, works on any Python version)

```bash
git clone <this-repo>
cd trumpet_sheet_music_restorer
docker-compose up -d --build
# Open http://localhost
```

### Option 2: Local Dev (Python 3.11 or 3.12 recommended)

**Backend:**
```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

**Frontend (separate terminal):**
```bash
cd frontend
npm install
npm run dev
```

Then open `http://localhost:5173`.

---

## How It Works (The Pipeline)

```
Input (image/audio/mic)
       │
       ▼
┌─────────────────────┐
│  Image Pipeline     │  OpenCV: perspective → deskew → de-torn → de-blur
│  (existing code)    │  OMR: oemer / Audiveris → MusicXML
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  Audio Pipeline     │  CREPE (ONNX) + librosa onset detection
│  (new)              │  Basic Pitch fallback → rhythm quantization
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  music21 Rebuild    │  B♭ transposition, range check (F#3–G6),
│  (shared)           │  cutoff healing, idiomatic beaming
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  MuseScore CLI      │  Vector PDF output
└─────────────────────┘
```

---

## Architecture

**Backend:** FastAPI + Celery + Redis + PostgreSQL + SQLAlchemy 2.0
- REST API with JWT auth, rate limiting, API keys
- 4 Celery queues: `processing`, `image_processing`, `audio_processing`, `engraving`
- S3-compatible storage (local / AWS S3 / Cloudflare R2 / MinIO)
- Structured logging (structlog), Prometheus metrics, Sentry

**Frontend:** React 18 + TypeScript + Vite + Tailwind CSS
- PWA with service worker (installable on iOS/Android)
- WebSocket progress updates + polling fallback
- PDF.js viewer with zoom/rotate, comparison slider
- Zustand for state, TanStack Query for server state

**Key Files:**
```
backend/
├── app/
│   ├── api/v1/            # auth, jobs, users, library
│   ├── audio/             # transcription.py (CREPE + Basic Pitch)
│   ├── pipelines/         # image_pipeline.py, audio_pipeline.py
│   ├── workers/           # Celery tasks
│   └── models/            # User, Job, Correction, APIKey
├── requirements.txt
└── Dockerfile

frontend/
├── src/
│   ├── components/        # UI, upload, job, result, layout
│   ├── pages/             # Home, Upload, JobStatus, Result, Library, Auth, Settings
│   ├── hooks/             # useJob, useAudioRecorder, useAuth
│   ├── lib/               # api.ts, websocket.ts, utils
│   └── store/             # Zustand stores
└── Dockerfile + nginx.conf
```

---

## Python Version Note

**Use Python 3.11 or 3.12.** 

Python 3.15 (released late 2024) doesn't have pre-built wheels for many scientific packages on Windows. You'll hit build errors for `numpy`, `opencv`, `onnxruntime`, `tensorflow` unless you have Visual Studio Build Tools installed.

**Workarounds:**
- Use Docker (recommended) — handles everything in Linux containers
- Install VS Build Tools with "Desktop development with C++" workload
- Use the minimal requirements in `PYTHON_VERSION_REQUIREMENTS.md` (drops CREPE/TensorFlow, uses `basic-pitch` + `opencv-python-headless`)

---

## Roadmap / Known Issues

- [ ] Hybrid fusion: combine image + audio of same piece for best transcription
- [ ] Multi-instrument support (alto sax, clarinet, trombone, flute)
- [ ] Real-time collaboration / shared editing
- [ ] Native iOS/Android apps with offline sync
- [ ] User corrections → model retraining pipeline
- [ ] MuseScore/Dorico/Finale plugins

**Current limitations:**
- OMR is experimental — rhythms, rests, dynamics may be wrong. Always review MusicXML in MuseScore before printing.
- Audio transcription works best for monophonic trumpet. Polyphonic/chordal audio uses Basic Pitch fallback.
- CREPE requires Python 3.11–3.14 (onnxruntime limitation). On 3.15+, falls back to Basic Pitch.

---

## License

MIT — do whatever you want.

---

## Acknowledgments

Built on the shoulders of giants:
- **oemer** — deep learning OMR
- **CREPE** — pitch estimation
- **basic-pitch** — polyphonic transcription
- **music21** — musicology toolkit
- **MuseScore** — notation software
- **OpenCV** — computer vision
- **librosa** — audio analysis

---

*Built because I got tired of manually transcribing messy scans. Hope it saves you time too.*