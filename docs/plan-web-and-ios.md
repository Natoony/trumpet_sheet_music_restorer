# Plan: one app for the browser and iOS

**Goal:** a player can sign in, scan a page or a recording, and save a clean part for their instrument, in a browser or on an iPhone.

**Shape:** the React app in `frontend/` is the only client. Capacitor wraps the same build for iOS. The FastAPI server does the slow work: reading notes from a page and engraving the PDF. Transcribe runs on the device and needs no server.

## Approaches considered

| Approach | Trade-off | |
|---|---|---|
| Capacitor around the web app | One codebase, no Mac needed until the build | Chosen |
| React Native | Native controls, but every screen and the score drawing written twice | |
| Web app on the home screen only | No build at all, but no App Store and weak file sharing | |

## Decisions

- Browsers hold the refresh token in an HttpOnly cookie. The iOS app holds it in the keychain, because its pages come from `capacitor://localhost` and cannot use that cookie.
- Access tokens live in memory only.
- `VITE_SERVER_URL` sets the server for the iOS build. In the browser it is empty: the API is on the same origin.
- Saving a file downloads it in a browser and opens the share sheet on iOS. All of that is in `src/lib/platform.ts`.
- The service worker is left out of the iOS build. It would serve old files after an app update.
- Development needs no other services: SQLite, and jobs inside the API (`JOB_RUNNER=inline`). Production uses Postgres and Celery.
- Password reset, email verification, combined image and audio jobs, folders and tags have no screens until the server really does them.

## Steps

1. Server: sign-in, uploads, jobs, progress, downloads. Checked by `backend/tests`.
2. Score drawing and editing in `src/lib/scribe`, checked by unit tests.
3. Screens: home, scan, job, transcribe, settings, sign in. Checked by type check and `e2e/`.
4. iOS project, icons, permission texts, share sheet, keychain.
5. GitHub Actions: build for the simulator, launch, take a screenshot.
6. Polish against `DESIGN.md`, README.

## Most likely to go wrong for a real player

- The connection drops while a page is being read: the job page falls back to asking every few seconds.
- The app opens with no connection: it says so and offers to try again. It does not sign the player out.
- Two browser tabs refresh the session at once: they take turns.
- A recording starts on the first note, or has no melody in it.
- A long tune: the PDF breaks between staves, never through one.
