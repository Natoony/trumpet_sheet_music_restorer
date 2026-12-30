# Python versions

Use Python 3.11 to 3.14. The backend tests were last run on 3.13.

oemer, which reads the notes, depends on onnxruntime, and onnxruntime has no package for 3.15 yet. The rest of the server may install on 3.15, but scanning will not work.

To check an environment:

```bash
python -c "import cv2, numpy, librosa, music21, onnxruntime; print('ready')"
```

`onnxruntime` is installed together with oemer on the first scan, so it is missing before that.
