# How it fits together

```
 Browser ─┐                         ┌─ SQLite or Postgres: accounts, jobs
          ├─ React app ── FastAPI ──┼─ Disk or S3: uploads, results
 iOS app ─┘      │                  └─ Job runner: inside the API, or Celery
                 │                              │
        Transcribe, on the device      clean → read → rebuild → engrave
                                       OpenCV  oemer  music21   MuseScore
```

## Restoring a page

1. `POST /api/v1/jobs/image` stores the file and makes a job.
2. The runner straightens and sharpens each page, reads the notes, saves them at concert pitch, and has MuseScore draw the PDF.
3. The app follows progress on a WebSocket. If that drops, it asks every few seconds.
4. `GET /api/v1/jobs/{id}/parts/{instrument}` writes the saved score out for one instrument, as `/xml` or `/pdf`. Nothing is read again, so changing the instrument takes seconds. [More about instruments](docs/instruments.md).

`JOB_RUNNER=inline` runs jobs one at a time inside the API and needs nothing else installed. Jobs cut off by a restart are marked as failed. `JOB_RUNNER=celery` needs Redis and a worker.

## Transcribing a recording

All of it is in `frontend/src/lib/scribe` and runs on the device:

`audio.ts` decodes the sound, `engine.js` finds the notes in a web worker, `score.js` works out rhythm, key and spelling, `instruments.ts` writes the notes for the chosen instrument, `render.js` draws the staves, `edit.ts` applies corrections and `pdf.ts` lays out the pages.

The server has its own audio route, which uses librosa's pYIN pitch tracker, or CREPE if you install it. The app does not use it.

## Playing a score

`playScore` in `audio.ts` plays notes that are at concert pitch, with the recorded sound of the instrument's `program` from `sounds.ts`. A finished scan is played from its concert pitch MusicXML, which `musicxml.ts` reads, so it sounds the same height whichever instrument it is written out for. Each instrument is one file of 45 to 740 KB, fetched when it is first played. The iOS app has all of them inside.

## Signing in

- Access tokens last 15 minutes and are kept in memory only.
- Refresh tokens last 30 days and work once each. A browser holds its token in an HttpOnly cookie, out of reach of page scripts. The iOS app holds its token in the keychain, because its pages come from `capacitor://localhost` and cannot use that cookie.
- Signing out revokes the token on the server. Deleting an account removes its jobs, files and tokens.

## Browser and iOS

`src/lib/platform.ts` is the only file that knows about iOS: the server address, the keychain and the share sheet. The iOS build has no service worker, which would serve old files after an app update.
