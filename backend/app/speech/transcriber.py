"""Verbatim speech recognition with faster-whisper.

Whisper tends to "clean up" speech: it drops fillers and false starts. IELTS fluency
depends on exactly those, so the decoder is primed with a disfluent example prompt,
which makes it far more likely to keep "um", "uh" and repetitions in the output.
Voice-activity filtering is off so word timings keep the real pauses.
"""

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..analysis.fluency import Word
from ..config import get_settings
from .audio import SAMPLE_RATE, load_audio

log = logging.getLogger(__name__)

VERBATIM_PROMPT = "Umm, let me think, uh... I, I would say that, um, it's like, hmm, quite interesting."


@dataclass
class Transcription:
    text: str
    words: list[Word]
    duration_s: float
    audio: np.ndarray | None = field(default=None, repr=False)  # 16 kHz mono signal for later stages


class Transcriber:
    def __init__(self) -> None:
        self._model = None
        self._lock = threading.Lock()
        self.load_error: str | None = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def _get_model(self):
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                settings = get_settings()
                log.info("Loading speech model %s (%s, %s)", settings.whisper_model, settings.whisper_device, settings.whisper_compute_type)
                try:
                    self._model = WhisperModel(
                        settings.whisper_model,
                        device=settings.whisper_device,
                        compute_type=settings.whisper_compute_type,
                    )
                    self.load_error = None
                except Exception as exc:
                    self.load_error = f"{type(exc).__name__}: {exc}"
                    raise
            return self._model

    def transcribe(self, audio_path: Path) -> Transcription:
        audio = load_audio(audio_path)
        return self.transcribe_array(audio)

    def transcribe_array(self, audio: np.ndarray, prompt: str | None = VERBATIM_PROMPT) -> Transcription:
        """`prompt=None` turns the verbatim prompt off (used by the ASR ablation eval)."""
        model = self._get_model()
        segments, _info = model.transcribe(
            audio,
            language="en",
            beam_size=5,
            word_timestamps=True,
            vad_filter=False,
            initial_prompt=prompt,
            condition_on_previous_text=False,
        )
        words: list[Word] = []
        for segment in segments:
            for w in segment.words or []:
                text = w.word.strip()
                if text:
                    words.append(Word(text=text, start=float(w.start), end=float(w.end), probability=float(w.probability)))
        text = " ".join(w.text for w in words)
        return Transcription(text=text, words=words, duration_s=round(len(audio) / SAMPLE_RATE, 2), audio=audio)


transcriber = Transcriber()
