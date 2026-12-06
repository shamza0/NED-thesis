"""Speech layer tests that need no audio hardware or model download."""
import pytest
from speech.metrics import wer
from speech.transcriber import normalize_transcript, transcribe, SpeechUnavailable
import speech.transcriber as T


def test_wer_identical_is_zero():
    assert wer("top five restaurants", "Top five restaurants.") == 0.0


def test_wer_counts_errors():
    assert wer("a b c d", "a x c") == pytest.approx(0.5)   # 1 substitution + 1 deletion over 4 words
    assert wer("", "") == 0.0 and wer("", "x") == 1.0


def test_domain_terms_normalised():
    assert normalize_transcript("split of easy paisa and jazz cash") == "split of easypaisa and jazzcash"
    assert "Gulshan-e-Iqbal" in normalize_transcript("orders in gulshan e iqbal")
    assert normalize_transcript("revenue in p k r") == "revenue in PKR"


def test_missing_engine_gives_friendly_error(monkeypatch):
    monkeypatch.setattr(T, "_models", {})
    import builtins
    real = builtins.__import__

    def fake(name, *a, **k):
        if name == "faster_whisper":
            raise ImportError("nope")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake)
    with pytest.raises(SpeechUnavailable, match="pip install faster-whisper"):
        transcribe(b"")


def test_wav_decoding_resamples_stereo_44k_to_16k_mono():
    import io, wave
    import numpy as np
    from speech.transcriber import _wav_to_array
    rate, secs = 44100, 1.0
    t = np.arange(int(rate * secs)) / rate
    mono = (np.sin(2 * np.pi * 440 * t) * 20000).astype("<i2")
    stereo = np.column_stack([mono, mono]).tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate); w.writeframes(stereo)
    x = _wav_to_array(buf.getvalue())
    assert x.dtype == np.float32 and abs(len(x) - 16000) <= 2
    assert 0.5 < float(np.abs(x).max()) <= 1.0


def test_non_wav_bytes_return_none():
    from speech.transcriber import _wav_to_array
    assert _wav_to_array(b"ID3\x03not a wav") is None
