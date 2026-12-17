"""Decode any supported recording (WebM/Opus, Ogg, WAV, M4A, MP3) to 16 kHz mono float32.

Decoding once here (instead of inside faster-whisper) gives every analysis stage the same
signal and avoids an incompatibility between faster-whisper 1.2 and PyAV 19, which
removed the `metadata_errors` argument faster-whisper passes to `av.open`.
"""

from pathlib import Path

import av
import numpy as np

SAMPLE_RATE = 16_000


def load_audio(path: Path | str, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    resampler = av.AudioResampler(format="s16", layout="mono", rate=sample_rate)
    chunks: list[np.ndarray] = []
    with av.open(str(path), mode="r") as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if stream is None:
            raise ValueError("The file has no audio track.")
        for frame in container.decode(stream):
            frame.pts = None
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):  # flush
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return (np.concatenate(chunks).astype(np.float32) / 32768.0).clip(-1.0, 1.0)
