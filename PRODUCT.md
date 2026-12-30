# Product Notes

## The Pitch

The only tool that takes a crumpled photo, a blurry scan, a recording, or a hummed melody and spits out a clean, engraved B♭ trumpet part you can sight-read tonight.

## The Problem

Musicians waste hours manually transcribing, cleaning up scans, and engraving parts. Existing tools do ONE thing: OCR *or* audio transcription *or* notation. None handle real-world messiness (torn pages, bad lighting, background noise, rubato playing).

## The Solution

Unified pipeline accepting **any musical input** → **publication-grade B♭ trumpet PDF + editable MusicXML**.

| Input | Handles |
|-------|---------|
| Image/PDF | Torn, skewed, blurry, cut-off, multi-page |
| Audio File | MP3/WAV/FLAC — solo, ensemble, practice room recordings |
| Live Mic | Real-time pitch tracking → instant notation |
| Hum/Sing | Monophonic melody → quantized trumpet part |

## Core Value Props

1. **Restoration-first OCR** — OpenCV fixes the scan *before* recognition (deskew, de-torn, de-blur, perspective correction)
2. **Audio-to-Score** — CREPE/ONNX pitch detection + onset detection + rhythm quantization → MusicXML
3. **Trumpet-specialized** — Range validation (F#3–G6), transposition (concert↔B♭), idiomatic beaming/articulation
4. **MuseScore engraving** — Vector PDF output, not bitmap
5. **Zero-setup web app** — Runs in browser, no install for end users

## Target Users

- **Primary:** Trumpet players (students → pros) who need clean parts *now*
- **Secondary:** Band directors, arrangers, composers transcribing recordings
- **Tertiary:** Music educators creating exercises from recordings

## Business Model (Path to $1B)

| Tier | Price | Features |
|------|-------|----------|
| Free | $0 | 3 scans/mo, 30s audio, watermarked PDF |
| Pro | $12/mo | Unlimited, batch, no watermark, MusicXML, API access |
| Team | $49/mo | Shared library, comments, LMS integration, SSO |
| Enterprise | Custom | On-prem, white-label, SLA, custom instruments |

## Moats

1. **Restoration pipeline** — 2+ years of OpenCV tuning for torn/skewed/blurry music
2. **Trumpet specialization** — Range checks, transposition, mute detection, articulation inference
3. **Hybrid input** — Fuse photo + audio of same piece → best-of-both transcription
4. **Data flywheel** — User corrections (opt-in) retrain OMR + pitch models

## Success Metrics

- **Activation:** % users who download a PDF within 5 min of first visit
- **Quality:** <5% manual edit rate on Pro output (measured via MusicXML diff)
- **Retention:** 40% MoM for Pro, 60% for Team
- **Viral:** 1.5 invites per Pro user via shareable "before/after" clips

## Technical Non-Negotiables

- Python 3.11+ backend (FastAPI + Celery + Redis)
- React/TypeScript frontend (Vite, Tailwind, shadcn/ui)
- PostgreSQL + S3 (or local filesystem)
- WebSocket progress updates
- Offline-capable PWA for iOS/Android
- Sub-30s p95 for image, sub-60s for 2-min audio