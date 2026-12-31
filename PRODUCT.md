# Product Notes

These are aims, not a list of what is built. The [README](README.md) says what works today.

## The Pitch

The only tool that takes a crumpled photo, a blurry scan, a recording, or a hummed melody and spits out a clean, engraved part for your instrument that you can sight-read tonight.

## The Problem

Musicians waste hours manually transcribing, cleaning up scans, and engraving parts. Existing tools do ONE thing: OCR *or* audio transcription *or* notation. None handle real-world messiness (torn pages, bad lighting, background noise, rubato playing).

## The Solution

Unified pipeline accepting **any musical input** → **publication-grade PDF + editable MusicXML, for any instrument**.

| Input | Handles |
|-------|---------|
| Image/PDF | Torn, skewed, blurry, cut-off, multi-page |
| Audio File | MP3/WAV/FLAC — one melody at a time |
| Live Mic | Real-time pitch tracking → instant notation |
| Hum/Sing | Monophonic melody → quantized part |

## Core Value Props

1. **Restoration-first OCR** — OpenCV fixes the scan *before* recognition (deskew, de-torn, de-blur, perspective correction)
2. **Audio-to-Score** — pitch and onset detection on the player's own device, rhythm quantization → MusicXML
3. **Every instrument** — One score at concert pitch, written out for 67 instruments with the right key, clef and range check
4. **MuseScore engraving** — Vector PDF output, not bitmap
5. **Zero-setup web app** — Runs in browser, no install for end users

## Target Users

- **Primary:** Players of any instrument (students → pros) who need clean parts *now*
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

1. **Restoration pipeline** — OpenCV cleanup for torn/skewed/blurry music
2. **Instrument knowledge** — Range checks, transposition, clef choice, articulation inference
3. **Hybrid input** (not built) — Fuse photo + audio of same piece → best-of-both transcription
4. **Data flywheel** (not built) — User corrections (opt-in) retrain OMR + pitch models

## Success Metrics

- **Activation:** % users who download a PDF within 5 min of first visit
- **Quality:** <5% manual edit rate on Pro output (measured via MusicXML diff)
- **Retention:** 40% MoM for Pro, 60% for Team
- **Viral:** 1.5 invites per Pro user via shareable "before/after" clips

## Technical Non-Negotiables

- Python 3.11+ backend (FastAPI + Celery + Redis)
- React/TypeScript frontend (Vite, Tailwind)
- PostgreSQL + S3 (or local filesystem)
- WebSocket progress updates
- Installable web app, and an iOS app from the same code
- Aim: under 30s for a page. Today it takes several minutes
