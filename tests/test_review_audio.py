import io
import wave

import numpy as np
import pytest

from ui.review_audio import (
    SPEED_FALLBACK,
    SPEED_PRESETS,
    build_wav,
    next_speed,
    read_speed,
)


def test_build_wav_roundtrip() -> None:
    audio = np.linspace(-0.5, 0.5, 1600, dtype=np.float32)
    with wave.open(io.BytesIO(build_wav(audio, 16000)), "rb") as w:
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.getframerate() == 16000
        assert w.getnframes() == len(audio)


def test_build_wav_empty() -> None:
    with wave.open(io.BytesIO(build_wav(np.zeros(0, np.float32), 16000)), "rb") as w:
        assert w.getnframes() == 0


def test_build_wav_clips_and_nan() -> None:
    audio = np.array([2.0, -2.0, np.nan], dtype=np.float32)
    with wave.open(io.BytesIO(build_wav(audio, 16000)), "rb") as w:
        samples = np.frombuffer(w.readframes(w.getnframes()), "<i2")
    assert samples.tolist() == [32767, -32767, 0]


def _read_pcm16(wav: bytes) -> np.ndarray:
    with wave.open(io.BytesIO(wav), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2")


def test_build_wav_int16_passthrough() -> None:
    audio = np.array([0, 1000, -1000, 32767, -32768], np.int16)
    samples = _read_pcm16(build_wav(audio, 16000))
    assert np.array_equal(samples, audio)


def test_build_wav_int16_not_clipped_to_full_scale() -> None:
    audio = np.full(100, 500, np.int16)
    samples = _read_pcm16(build_wav(audio, 16000))
    assert (samples == 500).all()


def test_build_wav_int32_clipped_to_int16() -> None:
    audio = np.array([100000, -100000, 5], np.int32)
    samples = _read_pcm16(build_wav(audio, 16000))
    assert samples.tolist() == [32767, -32768, 5]


def test_build_wav_float_unchanged_scale() -> None:
    samples = _read_pcm16(build_wav(np.array([0.5], np.float32), 16000))
    assert abs(int(samples[0]) - 16383) <= 1


def test_read_speed_valid() -> None:
    assert read_speed(1.5) == 1.5
    assert read_speed("2") == 2.0


@pytest.mark.parametrize("raw", [0, -1, "abc", None, float("inf"), float("nan"), 99])
def test_read_speed_fallback(raw: object) -> None:
    assert read_speed(raw) == SPEED_FALLBACK


def test_next_speed_cycle() -> None:
    seen = [SPEED_PRESETS[0]]
    for _ in range(len(SPEED_PRESETS)):
        seen.append(next_speed(seen[-1]))
    assert seen == [1.0, 1.25, 1.5, 1.8, 2.0, 2.5, 1.0]


def test_next_speed_off_preset() -> None:
    assert next_speed(1.7) == 1.8
    assert next_speed(3.0) == 1.0
