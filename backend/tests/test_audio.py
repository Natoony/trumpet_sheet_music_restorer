"""Transcribes a synthesized tune with the engine that needs no extra packages."""

import asyncio

import numpy as np
import pytest
import soundfile

from app.audio import transcription
from app.audio.transcription import transcribe_audio_file
from app.pipelines import audio_pipeline

TUNE = [60, 62, 64, 65, 67, 65, 64, 60]  # concert C D E F G F E C


def _write_tune(path, rate=22050):
    t = np.arange(int(0.5 * rate)) / rate
    notes = []
    for midi in TUNE:
        f = 440 * 2 ** ((midi - 69) / 12)
        wave = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 6))
        notes.append(wave * np.minimum(1, t * 50) * np.exp(-3 * t))
    soundfile.write(path, 0.3 * np.concatenate(notes), rate)


def test_pyin_hears_the_tune(tmp_path):
    source = tmp_path / "tune.wav"
    _write_tune(source)
    result = asyncio.run(transcribe_audio_file(source, engine="auto"))
    assert result.engine_used == "pyin"
    assert [s.midi_note for s in result.segments] == TUNE


def test_long_recordings_are_refused(tmp_path, monkeypatch):
    source = tmp_path / "tune.wav"
    _write_tune(source)
    monkeypatch.setattr(transcription.settings, "AUDIO_MAX_DURATION_SECONDS", 2)
    with pytest.raises(ValueError, match="minutes long"):
        asyncio.run(transcribe_audio_file(source))


def test_part_is_written_a_tone_above_the_recording(tmp_path, monkeypatch):
    source = tmp_path / "tune.wav"
    _write_tune(source)
    seen = {}

    def rebuild(**kwargs):
        seen.update(kwargs)
        kwargs["output_xml_path"].write_text("<score/>")
        kwargs["output_pdf_path"].write_bytes(b"%PDF")

    monkeypatch.setattr(audio_pipeline, "rebuild_trumpet_score", rebuild)
    asyncio.run(audio_pipeline.run_audio_pipeline(source, tmp_path / "work", {"tempo_hint_bpm": 120}))
    assert seen["transpose_semitones"] == 2
