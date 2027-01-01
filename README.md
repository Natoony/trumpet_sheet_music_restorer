# Sheet Music Restorer

Photograph a worn page, or record a tune, and get back a clean part as a PDF and as MusicXML. Scores are shown at concert pitch, and you can transpose them for 67 instruments. It runs in a web browser, and the same code builds an iPhone and iPad app.

![A transcribed tune in the app](docs/transcribe.png)

## What it does

| | Restore a page | Transcribe a recording |
|---|---|---|
| You give it | A photo, a scan or a PDF | The microphone, or an audio file |
| You get | PDF and MusicXML | PDF, MusicXML and MIDI |
| Where it runs | On the server | In your browser or phone; the recording is never uploaded |
| Account | Needed | Not needed |
| Time | Several minutes a page | Seconds |

**Written for** is the instrument a page was printed for. The app asks, because the notes alone do not show it. **Show for** is the instrument you want to play it on, and you can change it at any time. For example, a C on a B♭ trumpet page is a B♭ at concert pitch and a G on alto saxophone.

**Check the result before you play it.** Printed music with one part on each staff works best. Handwriting is usually misread, and a recording must be one melody at a time. Only one line of notes is kept, so chords and piano left hands are left out.

## Run it on your computer

You need:

- Python 3.11 to 3.14. The note reader has no package for 3.15 yet.
- Node 24 or newer
- [MuseScore 4](https://musescore.org), which draws the restored PDF

Start the server:

```bash
cp .env.example backend/.env    # then change SECRET_KEY
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Start the app in a second terminal, then open <http://localhost:5173>:

```bash
cd frontend
npm ci
npm run dev
```

The first scan also installs the note reader (oemer) and downloads its models, so it takes longer.

## Build the iOS app

You need a Mac with Xcode 27. The app runs on iOS 16 or newer.

```bash
cd frontend
npm ci
VITE_SERVER_URL=https://your-server.example npm run build:ios
npx cap open ios
```

In Xcode, choose your team under *Signing & Capabilities*, pick a device and press Run.

- `VITE_SERVER_URL` is the address of your server, without `/api`. Without it, Transcribe works and scanning does not.
- The server must allow the app: keep `capacitor://localhost` in `CORS_ORIGINS`.
- To put it on your own iPhone, a free Apple account is enough. The App Store and TestFlight need the paid Apple Developer Program.

No Mac? [`ios.yml`](.github/workflows/ios.yml) compiles the app on GitHub after each push to `web-and-ios`, opens it in the simulator and saves a screenshot. That build is not signed, so it cannot be installed on a phone.

## Test it

```bash
cd backend && pytest                      # server
cd frontend && npm test                   # note finding, score drawing, sign-in
cd frontend && npm run build && npm run e2e   # whole app in a real browser
```

The browser tests start their own server with an empty database. Set `PYTHON` to the interpreter in your `venv`, and `BROWSER_CHANNEL=chrome` or `msedge` to use a browser you already have. They replace the slow note reader with a stand-in; set `E2E_REAL_SCAN=1` to use the real one.

## Known limits

- The server cannot send email, so there is no password reset and addresses are not verified.
- The Docker files are there for a server with Postgres and Celery, but the images have not been built since they were repaired.
- Scans run one at a time unless you run Celery workers.

## Where things are

| Path | What |
|---|---|
| `frontend/src/pages` | The screens |
| `frontend/src/lib/scribe` | Finding notes in a recording, drawing and editing the score |
| `frontend/src/assets/samples` | The instrument sounds, made by `frontend/scripts/make_samples.py` |
| `frontend/ios` | The Xcode project |
| `backend/app` | Accounts, uploads and jobs |
| `restore_score.py`, `score_builder.py` | Cleaning, reading and rebuilding a page. Also works from the command line |
| `instruments.json`, `instruments.py` | The instruments, and [how music moves between them](docs/instruments.md) |
| `app.py` | An older Streamlit screen for the same scanner |

More: [how it fits together](ARCHITECTURE.md), [the design](DESIGN.md), [Python versions](PYTHON_VERSION_REQUIREMENTS.md).

## Licence

MIT. Built on copisteria, PP-OCRv5, oemer, music21, MuseScore, OpenCV, librosa and Capacitor.

The instrument sounds come from the FluidR3 soundfont, copyright (c) 2000-2002, 2008 Frank Wen, under the [MIT licence](frontend/public/sounds-licence.txt).

This product includes software developed by KobiMusic: [copisteria](https://github.com/kobimusic/copisteria), under the Apache License 2.0.
