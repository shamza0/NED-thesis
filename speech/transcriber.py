"""Offline speech-to-text using faster-whisper (CTranslate2). 100% local — no network at inference.

The first use downloads the model weights once (cached by Hugging Face); after that it works offline.
"""
import io
import re
import time
import wave
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Union

DEFAULT_MODEL = "base.en"      # tiny.en < base.en < small.en < medium.en  (accuracy ↑, speed ↓)
STT_MODELS = ["tiny.en", "base.en", "small.en"]

# Domain vocabulary: biasing Whisper with it measurably reduces errors on names/jargon.
DOMAIN_PROMPT = (
    "Questions about food delivery orders in Karachi: restaurants, riders, customers, revenue, "
    "payment methods easypaisa, jazzcash, cash, card. Zones: Clifton, DHA, Gulshan-e-Iqbal, Saddar. "
    "Cuisines: Biryani, BBQ, Pizza, Chinese, Fast Food, Desi, Dessert. Currency is PKR."
)

# Common mis-transcriptions of the domain terms → canonical form.
_FIXES = [
    (r"\beasy\s*pa+i?sa\b", "easypaisa"),
    (r"\bjazz\s*cash\b", "jazzcash"),
    (r"\bgul?shan[\s-]*e?[\s-]*iqbal\b", "Gulshan-e-Iqbal"),
    (r"\bd\.?\s?h\.?\s?a\b\.?", "DHA"),
    (r"\bp\.?\s?k\.?\s?r\b\.?", "PKR"),
    (r"\bbarbe?que\b|\bbarbecue\b", "BBQ"),
]


class SpeechUnavailable(RuntimeError):
    """Raised when the speech engine isn't installed / can't load."""


@dataclass
class TranscriptResult:
    text: str
    latency: float         # seconds spent transcribing
    audio_seconds: float   # length of the audio
    model: str


_models: dict = {}
_lock = threading.Lock()


def normalize_transcript(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    for pat, repl in _FIXES:
        text = re.sub(pat, repl, text, flags=re.IGNORECASE)
    return text


def _load(model_size: str):
    with _lock:
        if model_size not in _models:
            try:
                from faster_whisper import WhisperModel
            except ImportError as e:
                raise SpeechUnavailable(
                    "faster-whisper is not installed. Run: pip install faster-whisper"
                ) from e
            try:
                _models[model_size] = WhisperModel(model_size, device="auto", compute_type="int8")
            except Exception as e:  # download failure, corrupt cache, ...
                raise SpeechUnavailable(f"Could not load Whisper model '{model_size}': {e}") from e
        return _models[model_size]


def _wav_to_array(src):
    """Decode PCM WAV (path or bytes) to 16 kHz mono float32 without PyAV. Returns None if not a PCM WAV."""
    import numpy as np
    try:
        fh = io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else str(src)
        with wave.open(fh, "rb") as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(n)
    except (wave.Error, EOFError, FileNotFoundError, OSError):
        return None
    if width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        return None
    if ch > 1:
        x = x[: len(x) - len(x) % ch].reshape(-1, ch).mean(axis=1)
    if rate != 16000 and len(x):
        t_new = np.arange(0, len(x) / rate, 1 / 16000)
        x = np.interp(t_new, np.arange(len(x)) / rate, x).astype(np.float32)
    return x


def transcribe(audio: Union[bytes, str, Path], model_size: str = DEFAULT_MODEL,
               use_domain_prompt: bool = True) -> TranscriptResult:
    """Transcribe a WAV/MP3/etc. (bytes or file path) to text."""
    model = _load(model_size)
    # Prefer our own WAV decoding (no PyAV dependency); fall back to faster-whisper's decoder for mp3 etc.
    src = _wav_to_array(audio)
    if src is None:
        src = io.BytesIO(audio) if isinstance(audio, (bytes, bytearray)) else str(audio)
    t0 = time.perf_counter()
    segments, info = model.transcribe(
        src, language="en", beam_size=5, vad_filter=True, temperature=0.0,
        initial_prompt=DOMAIN_PROMPT if use_domain_prompt else None,
    )
    text = normalize_transcript(" ".join(s.text.strip() for s in segments))
    return TranscriptResult(text=text, latency=time.perf_counter() - t0,
                            audio_seconds=float(len(src) / 16000 if hasattr(src, 'dtype') else info.duration), model=model_size)
