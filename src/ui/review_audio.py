"""Pure audio and playback-speed helpers for the review dialog (no Qt)."""

import io
import math
import wave

import numpy as np

SPEED_PRESETS: tuple[float, ...] = (1.0, 1.25, 1.5, 1.8, 2.0, 2.5)
SPEED_FALLBACK: float = 1.8
_SPEED_MAX: float = 4.0


def build_wav(audio: np.ndarray, sample_rate: int) -> bytes:
    """Encode mono audio as a PCM16 WAV file in memory.

    Integer input (microphone capture is int16) is written without scaling and
    clipped to the int16 range. Float input is taken as [-1, 1] and scaled to int16.
    """
    raw = np.asarray(audio)
    if np.issubdtype(raw.dtype, np.integer):
        # Clip before the cast: astype('<i2') silently wraps out-of-range ints.
        pcm = np.clip(raw, -32768, 32767).astype("<i2")
    else:
        samples = np.clip(np.nan_to_num(raw.astype(np.float32)), -1.0, 1.0)
        pcm = (samples * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def read_speed(raw: object) -> float:
    """Return a valid playback speed from a config value, else SPEED_FALLBACK."""
    if isinstance(raw, (int, float, str)):
        try:
            value = float(raw)
        except ValueError:
            return SPEED_FALLBACK
        if math.isfinite(value) and 0.0 < value <= _SPEED_MAX:
            return value
    return SPEED_FALLBACK


def next_speed(current: float) -> float:
    """Return the smallest preset greater than current, wrapping to the first preset."""
    for preset in SPEED_PRESETS:
        if preset > current:
            return preset
    return SPEED_PRESETS[0]
