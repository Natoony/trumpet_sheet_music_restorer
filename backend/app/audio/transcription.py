"""Audio transcription using CREPE and basic-pitch."""

import logging
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

import librosa
import numpy as np

from app.config import settings
from app.pipelines import CannotRead
from app.schemas.audio import AudioSegment, OnsetInfo, TranscriptionResult
from app.utils.logging import get_logger

logger = get_logger(__name__)

# CREPE constants
CREPE_SAMPLE_RATE = 16000
CREPE_HOP_LENGTH = 160  # 10ms frames
CREPE_FMIN = 32.70  # C1
CREPE_FMAX = 2093.00  # C7

# The range of a piano, which covers every instrument in instruments.json
PYIN_FMIN = 27.5  # A0
PYIN_FMAX = 4200.0  # C8
PYIN_RESOLUTION = 0.25  # semitones; enough to name a note, and it halves the work


def _check_crepe_available() -> bool:
    """Check if CREPE and its dependencies are available."""
    try:
        import crepe
        import onnxruntime
        return True
    except ImportError:
        return False


CREPE_AVAILABLE = _check_crepe_available()

if CREPE_AVAILABLE:
    import crepe
    import onnxruntime as ort
else:
    crepe = None
    ort = None
    logger.warning("CREPE and/or onnxruntime not available. Using basic-pitch as primary transcription engine.")


class CREPEPredictor:
    """CREPE pitch predictor using ONNX Runtime."""

    def __init__(self, model_capacity: str = "tiny"):
        if not CREPE_AVAILABLE:
            raise RuntimeError("CREPE is not available. Please install crepe and onnxruntime (requires Python 3.11-3.14).")
        self.capacity = model_capacity
        self.session = None
        self._load_model()

    def _load_model(self):
        """Load CREPE ONNX model."""
        # Model files would be bundled with the app
        # For now, we'll use the crepe package which downloads models
        self.crepe = crepe

    def predict(self, audio: np.ndarray, sample_rate: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """
        Predict pitch using CREPE.

        Returns:
            time: Frame times in seconds
            frequency: Fundamental frequency in Hz
            confidence: Confidence scores (0-1)
            activation: Activation matrix (frames x pitch_bins)
        """
        # Use crepe's predict function
        time, frequency, confidence, activation = self.crepe.predict(
            audio,
            sample_rate,
            model_capacity=self.capacity,
            viterbi=True,  # Use Viterbi smoothing
            step_size=10,  # 10ms hop
        )
        return time, frequency, confidence, activation


class BasicPitchPredictor:
    """Basic-pitch predictor for polyphonic transcription."""

    def __init__(self):
        self.model = None
        self._load_model()

    def _load_model(self):
        """Load basic-pitch model."""
        try:
            from basic_pitch import ICASSP_2022_MODEL_PATH
            from basic_pitch.inference import Model
            self.model = Model(ICASSP_2022_MODEL_PATH)
            logger.info("Basic-pitch model loaded")
        except Exception as e:
            logger.warning(f"Could not load basic-pitch: {e}")
            self.model = None

    def predict(self, audio_path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Predict notes using basic-pitch.

        Returns:
            intervals: Note onset/offset times (n_notes, 2)
            pitches: MIDI pitch numbers (n_notes,)
            confidences: Confidence scores (n_notes,)
        """
        if self.model is None:
            raise RuntimeError("Basic-pitch model not available")

        from basic_pitch.inference import predict
        model_output, midi_data, note_events = predict(str(audio_path), self.model)

        intervals = []
        pitches = []
        confidences = []

        for note in note_events:
            intervals.append([note["start_time"], note["end_time"]])
            pitches.append(note["pitch"])
            confidences.append(note.get("confidence", 1.0))

        return np.array(intervals), np.array(pitches), np.array(confidences)


def detect_onsets_librosa(audio: np.ndarray, sample_rate: int, threshold: float = 0.3) -> List[OnsetInfo]:
    """Detect note onsets using librosa's spectral flux."""
    # Compute onset strength
    onset_env = librosa.onset.onset_strength(y=audio, sr=sample_rate, hop_length=CREPE_HOP_LENGTH)

    # Detect onsets
    onset_frames = librosa.onset.onset_detect(
        onset_envelope=onset_env,
        sr=sample_rate,
        hop_length=CREPE_HOP_LENGTH,
        backtrack=True,
        pre_max=3,
        post_max=3,
        pre_avg=5,
        post_avg=5,
        delta=threshold,
        wait=5,
    )

    onset_times = librosa.frames_to_time(onset_frames, sr=sample_rate, hop_length=CREPE_HOP_LENGTH)

    # Get onset strengths
    strengths = onset_env[onset_frames]
    # Onsets are moved back to the quiet just before each note, so all can be zero.
    if np.any(strengths > 0):
        strengths = strengths / np.max(strengths)

    return [
        OnsetInfo(time=float(t), strength=float(s))
        for t, s in zip(onset_times, strengths)
    ]


def pitch_changes(time: np.ndarray, frequency: np.ndarray, valid: np.ndarray, hold: int = 5) -> List[float]:
    """
    Times where the pitch moves to another note and stays there for `hold` frames.
    A slurred or bowed note often starts too smoothly to have an onset.
    """
    runs = []  # [note, first frame, frames]
    for index in np.flatnonzero(valid & (frequency > 0)):
        note = int(round(69 + 12 * np.log2(frequency[index] / 440.0)))
        if runs and runs[-1][0] == note:
            runs[-1][2] += 1
        else:
            runs.append([note, index, 1])
    runs = [run for run in runs if run[2] >= hold]

    # Where two notes meet, a pitch between them can be heard for a moment.
    # shortcut: this also drops the middle of a scale played faster than 0.08 s a note.
    def passing(before, run, after):
        return run[2] < 8 and (before[0] < run[0] < after[0] or before[0] > run[0] > after[0])

    runs = [
        run for i, run in enumerate(runs)
        if not (0 < i < len(runs) - 1 and passing(runs[i - 1], run, runs[i + 1]))
    ]
    return [float(time[run[1]]) for last, run in zip(runs, runs[1:]) if run[0] != last[0]]


def segment_notes_from_pitch(
    time: np.ndarray,
    frequency: np.ndarray,
    confidence: np.ndarray,
    onsets: List[OnsetInfo],
    min_duration_ms: int = 50,
    confidence_threshold: float = 0.5,
) -> List[AudioSegment]:
    """
    Segment continuous pitch contour into discrete notes based on onsets.

    Args:
        time: Frame times from CREPE
        frequency: Fundamental frequencies
        confidence: CREPE confidence scores
        onsets: Detected onset times
        min_duration_ms: Minimum note duration
        confidence_threshold: Minimum confidence to consider a frame

    Returns:
        List of AudioSegment objects
    """
    # Filter low-confidence frames
    valid = confidence >= confidence_threshold
    if not np.any(valid):
        return []

    segments = []
    onset_times = [o.time for o in onsets]

    # A note already sounding when the recording starts has no onset of its own.
    # The note starts there, or at a change of pitch, and an onset close by belongs to that same start.
    near = 0.1
    starts = [float(time[valid][0]), *pitch_changes(time, frequency, valid)]
    if onset_times and onset_times[0] <= starts[0]:
        starts.pop(0)
    apart = [t for t in onset_times if all(abs(t - s) > near for s in starts)]
    # The pitch settles a moment after the note begins, so the onset gives the better time.
    exact = [min((t for t in onset_times if abs(t - s) <= near), key=lambda t: abs(t - s), default=s) for s in starts]
    onset_times = sorted({*apart, *exact})

    # Add end time
    end_time = time[-1]
    boundaries = onset_times + [end_time]

    for i in range(len(boundaries) - 1):
        start = boundaries[i]
        end = boundaries[i + 1]
        duration_ms = (end - start) * 1000

        if duration_ms < min_duration_ms:
            continue

        # Find frames in this segment
        mask = (time >= start) & (time < end) & valid
        if not np.any(mask):
            continue

        seg_freqs = frequency[mask]
        seg_conf = confidence[mask]

        # Median frequency (robust to octave jumps)
        median_freq = float(np.median(seg_freqs))
        mean_conf = float(np.mean(seg_conf))

        # Convert to MIDI
        if median_freq > 0:
            midi_note = int(round(69 + 12 * np.log2(median_freq / 440.0)))
            midi_note = max(0, min(127, midi_note))

            # Note name
            note_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
            octave = (midi_note // 12) - 1
            note_name = f"{note_names[midi_note % 12]}{octave}"
        else:
            midi_note = None
            note_name = None

        segments.append(AudioSegment(
            start_time=float(start),
            end_time=float(end),
            frequency_hz=median_freq,
            confidence=mean_conf,
            midi_note=midi_note,
            note_name=note_name,
        ))

    return segments


def estimate_tempo(audio: np.ndarray, sample_rate: int) -> float:
    """Estimate tempo in BPM."""
    tempo, _ = librosa.beat.beat_track(y=audio, sr=sample_rate)
    return float(np.atleast_1d(tempo)[0])


def estimate_time_signature(audio: np.ndarray, sample_rate: int, tempo_bpm: float) -> str:
    """Estimate time signature from beat pattern."""
    # Simplified: analyze beat strength at different subdivisions
    # This is a placeholder - real implementation would be more sophisticated
    return "4/4"


def estimate_key_signature(segments: List[AudioSegment]) -> Optional[str]:
    """Estimate key signature from note distribution."""
    if not segments:
        return None

    # Count pitch classes
    pitch_classes = [seg.midi_note % 12 for seg in segments if seg.midi_note is not None]
    if not pitch_classes:
        return None

    # Simple major key detection (Krumhansl-Schmuckler would be better)
    # For now, return the most common pitch class as tonic
    from collections import Counter
    counts = Counter(pitch_classes)
    tonic_pc = counts.most_common(1)[0][0]

    pc_to_key = {
        0: "C", 1: "Db", 2: "D", 3: "Eb", 4: "E", 5: "F",
        6: "F#", 7: "G", 8: "Ab", 9: "A", 10: "Bb", 11: "B",
    }
    return pc_to_key.get(tonic_pc, "C")


async def transcribe_audio_file(
    audio_path: Path,
    engine: str = "auto",
    crepe_capacity: str = "tiny",
    onset_threshold: float = 0.3,
    min_note_duration_ms: int = 50,
    quantize_rhythm: bool = True,
    tempo_hint_bpm: Optional[float] = None,
    time_signature_hint: Optional[str] = None,
    key_signature_hint: Optional[str] = None,
) -> TranscriptionResult:
    """
    Transcribe an audio file to note segments.

    Args:
        audio_path: Path to audio file
        engine: "crepe" | "basic-pitch" | "pyin" | "auto"
        crepe_capacity: CREPE model size
        onset_threshold: Onset detection sensitivity
        min_note_duration_ms: Minimum note duration
        quantize_rhythm: Whether to quantize note timings
        tempo_hint_bpm: Optional tempo hint
        time_signature_hint: Optional time signature hint
        key_signature_hint: Optional key signature hint

    Returns:
        TranscriptionResult with segments, onsets, tempo, time sig, key sig
    """
    # Load audio
    logger.info("Loading audio", path=str(audio_path))
    # Decodes at most one second past the limit, so a small file cannot unpack into hours.
    limit = settings.AUDIO_MAX_DURATION_SECONDS
    audio, sr = librosa.load(
        str(audio_path), sr=settings.AUDIO_SAMPLE_RATE, mono=True, duration=limit + 1
    )
    duration = len(audio) / sr
    if duration > limit:
        raise CannotRead(f"Recordings can be up to {limit // 60} minutes long.")

    # Detect onsets
    logger.info("Detecting onsets")
    onsets = detect_onsets_librosa(audio, sr, onset_threshold)

    segments = []
    engine_used = engine

    # Try CREPE first if available and requested
    if engine in ("crepe", "auto") and CREPE_AVAILABLE:
        try:
            logger.info("Running CREPE pitch detection", capacity=crepe_capacity)
            predictor = CREPEPredictor(crepe_capacity)
            time, frequency, confidence, _ = predictor.predict(audio, sr)
            segments = segment_notes_from_pitch(
                time, frequency, confidence, onsets, min_note_duration_ms
            )
            engine_used = "crepe"
        except Exception as e:
            logger.warning(f"CREPE failed: {e}")
            if engine == "crepe":
                raise

    # Fall back to basic-pitch if needed
    if engine in ("basic-pitch", "auto") and not segments:
        try:
            logger.info("Running basic-pitch")
            predictor = BasicPitchPredictor()
            intervals, pitches, confidences = predictor.predict(audio_path)

            # Convert to AudioSegment format
            segments = []
            for (start, end), pitch, conf in zip(intervals, pitches, confidences):
                duration_ms = (end - start) * 1000
                if duration_ms >= min_note_duration_ms:
                    note_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
                    octave = (pitch // 12) - 1
                    note_name = f"{note_names[pitch % 12]}{octave}"
                    freq = 440.0 * (2.0 ** ((pitch - 69) / 12.0))

                    segments.append(AudioSegment(
                        start_time=start,
                        end_time=end,
                        frequency_hz=freq,
                        confidence=float(conf),
                        midi_note=int(pitch),
                        note_name=note_name,
                    ))
            engine_used = "basic-pitch"
        except Exception as e:
            logger.warning(f"Basic-pitch failed: {e}")
            if engine == "basic-pitch":
                raise

    # pYIN ships with librosa, so it works when neither model is installed.
    if engine in ("pyin", "auto") and not segments:
        logger.info("Running pYIN pitch detection")
        frequency, _, confidence = librosa.pyin(
            audio, sr=sr, fmin=PYIN_FMIN, fmax=PYIN_FMAX, resolution=PYIN_RESOLUTION,
            hop_length=CREPE_HOP_LENGTH
        )
        frequency = np.nan_to_num(frequency)
        time = librosa.times_like(frequency, sr=sr, hop_length=CREPE_HOP_LENGTH)
        segments = segment_notes_from_pitch(
            time, frequency, np.where(frequency > 0, confidence, 0), onsets, min_note_duration_ms
        )
        engine_used = "pyin"

    if not segments:
        raise CannotRead("No notes were heard. Try a clear recording of one melody.")

    # Estimate tempo
    if tempo_hint_bpm:
        tempo = tempo_hint_bpm
    else:
        tempo = estimate_tempo(audio, sr)

    # Estimate time signature
    time_sig = time_signature_hint or estimate_time_signature(audio, sr, tempo)

    # Estimate key signature
    key_sig = key_signature_hint or estimate_key_signature(segments)

    logger.info(
        "Transcription complete",
        n_notes=len(segments),
        tempo=tempo,
        time_sig=time_sig,
        key_sig=key_sig,
        engine=engine_used,
    )

    return TranscriptionResult(
        segments=segments,
        onsets=onsets,
        estimated_tempo_bpm=tempo,
        estimated_time_signature=time_sig,
        estimated_key_signature=key_sig,
        duration_seconds=duration,
        sample_rate=sr,
        engine_used=engine_used,
    )