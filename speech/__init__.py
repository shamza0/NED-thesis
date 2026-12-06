"""Local speech-to-text layer. Sits in front of core.pipeline.ask(); core/ never imports it."""
from .transcriber import transcribe, TranscriptResult, SpeechUnavailable  # noqa: F401
