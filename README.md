# Trumpet Sheet Music Restorer

Takes a torn, blurry, tilted, or cutoff sheet music image or PDF and builds a clean, printable B-flat trumpet PDF. It cleans the scan with OpenCV, runs optical music recognition (OMR) with `oemer` or Audiveris, rebuilds the part with `music21`, and engraves the PDF with MuseScore 4.

It works from what the page shows. It does not generate missing music; cutoff measures are padded with rests so the score compiles, and you can label them with the "Label padded cutoff bars with [cutoff]" checkbox in the sidebar. OMR can still misread notes, so compare the output with the original before printing.

**Accuracy note:** OMR output is experimental. Rhythms, rests, and dynamics may be incorrect or missing. Review and correct the MusicXML in MuseScore before relying on or printing the score.

The program is a Streamlit web app. Run `app.py` or `restore_trumpet_score.py` to open it in your browser; the app calls the restoration pipeline in `restore_trumpet_score.py`.

## Requirements

- Windows (the setup notes are PowerShell), Python 3.11 or newer. Python 3.12, 3.13 and 3.14 run all parts of the app. Check with `python --version`.
- **Python 3.15 note:** the app starts on 3.15, but the `oemer` OMR engine cannot install there yet. Its engine (`onnxruntime`) has no package for 3.15. On 3.15, start the app with `py -3.14 app.py` (or `py -3.12 app.py`), or use Audiveris. Python 3.14 is the best single version for your projects right now.
- MuseScore 4 for the PDF step. It is auto-detected; set the path in the sidebar under Advanced / tool paths if needed.
- `oemer` (installed on first use) or Audiveris (installed separately) for OMR.

## Setup

Use your normal Python install. You do not need a virtual environment.

**Quick copy-paste (PowerShell):** open PowerShell and paste this block. It goes to the project folder, installs the packages and checks that they import.

```powershell
cd "C:\path\to\trumpet_sheet_music_restorer"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -c "import cv2, pymupdf, numpy, music21, streamlit; print('all ok')"
```

If the last line prints `all ok`, the packages are ready. If `requirements.txt` is missing, use this line in place of `python -m pip install -r requirements.txt`:

```powershell
python -m pip install opencv-python numpy pymupdf music21 streamlit
```

`oemer` is not in `requirements.txt`. The app installs it the first time it runs OMR. On Python 3.11 to 3.14 this works. On Python 3.15 it fails because `onnxruntime` has no 3.15 package; use `py -3.14 app.py` or Audiveris there.

If you have more than one Python installed, put `py -3.12` (or `py -3.13`, `py -3.14`) in place of `python` in the commands in this README.

You can skip the install commands in the copy-paste block. On the first run, `app.py` and `restore_trumpet_score.py` check for missing packages and install them with pip (`opencv-python`, `numpy`, `pymupdf`, `music21`, `streamlit`; and `oemer` when OMR starts). This needs internet access and can take a few minutes.

## Run the web UI

```powershell
python app.py
```

Run this from the `trumpet_sheet_music_restorer` folder. `app.py` starts Streamlit for you and opens the app in your browser. Keep the terminal open while you use the app. To stop the app, press Ctrl+C in the terminal or close it. `python -m streamlit run app.py` does the same thing if you prefer it.

How to use it:

1. Pick **Upload a file** to choose an image or PDF, or **Take a photo** to use your webcam. The browser asks for camera permission the first time; press Allow. Frame the page flat with all four corners visible, then take the photo.
2. Set the restoration options and score details in the sidebar if you want to change them.
3. Press **Scan and Restore Score**.
4. Press **Download PDF** when it is done. **Download MusicXML** is there too if you want to edit the notes in MuseScore.

The result area shows any warnings and the cleaned pages sent to OMR. Files are processed in a temporary folder; nothing is saved to disk by the app.

## Pipeline

1. **Load:** PDFs are rasterized at 400 DPI; images narrower than 2400 px are upscaled with Lanczos4.
2. **Clean (OpenCV):** perspective correction, staff-line deskew, torn-edge masking, denoise, shadow removal, sharpening.
3. **OMR:** `oemer` or Audiveris turns each cleaned page into MusicXML.
4. **Rebuild (`music21`):** sets treble clef for B-flat trumpet, preserves note timing across gaps and pages, applies the key/time overrides, optionally transposes, pads incomplete measures, and checks the playable range.
5. **Engrave:** MuseScore 4 CLI writes the final vector PDF.

## Files

- `restore_trumpet_score.py` — the restoration pipeline that the UI calls. Running it directly also starts the app.
- `app.py` — Streamlit UI and entry point. Run it with `python app.py`.
- `requirements.txt` — Python packages the app installs when they are missing.
- `.streamlit/config.toml` — colors and font settings for the Streamlit UI.
- `README.md` — this file.

## Troubleshooting

- **MuseScore not found:** set the path to `C:\Program Files\MuseScore 4\bin\MuseScore4.exe` in the sidebar under Advanced / tool paths.
- **`oemer` install fails (`onnxruntime` / `onnxruntime-gpu` has no matching distribution):** you are on Python 3.15. `onnxruntime` supports 3.11 to 3.14 only. Start the app with `py -3.14 app.py` (install it once with `winget install Python.Python.3.14`), or install Audiveris and choose the audiveris OMR engine in Advanced.
- **`No OMR engine found` but you did install `oemer`:** the app and `oemer` use different Pythons. Install `oemer` in the same Python that starts the app, for example `py -3.14 -m pip install oemer`, then start the app with `py -3.14 app.py`. The error message shows the Python path the app used.
- **`oemer` install or import fails on Python 3.11 to 3.14:** run `python -m pip install oemer` and read the error. Make sure `python --version` reports 3.11 or newer.
- **oemer ONNX error (`ConvTranspose` / `pads` must not contain negative values):** this is a failure loading oemer's ONNX model, not an image-size problem. Install its TensorFlow backend and Keras 2 compatibility package in the same Python with `python -m pip install "oemer[tf]" tf-keras`, then retry; the app automatically retries in Keras 2 compatibility mode and handles OpenCV 5's Hough-line and contour formats. Or install Audiveris and choose it under Advanced.
- **VS Code shows `Import "cv2" could not be resolved` (or `pymupdf`, `numpy`, `music21`):** VS Code uses a different Python than the one where you installed the packages. Run the Quick copy-paste block in PowerShell, find the Python path with `python -c "import sys; print(sys.executable)"`, then press `Ctrl+Shift+P` → **Python: Select Interpreter** and pick that Python. Reload the window with `Ctrl+Shift+P` → **Developer: Reload Window**. The imports are fine if the `all ok` check printed `all ok`.
- **Python version message on start:** the app needs Python 3.11 or newer. Install a newer Python and start the app with `py -3.12 app.py` (use your installed version number).
- **Wrong notes or rhythms:** check the warnings in the UI. Try the `audiveris` OMR engine, a higher PDF DPI in Advanced, or a cleaner scan.

## Possible next steps

- Support for more instruments (alto sax, clarinet, trombone, flute).
- Side-by-side preview of the restored image and the output.
- A quick editor for flagged cutoff measures before export.
