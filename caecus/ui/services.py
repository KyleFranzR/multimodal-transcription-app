"""Bridge between the UI and the processors (contract: process(path, progress_callback, is_cancelled) -> str)."""
import threading


class Transcriber:
    """Runs the processors. The speech model (caecus/models/main) is loaded once in the background."""

    def __init__(self):
        self._processors = {}  # document / image processors
        self._speech = None  # AudioProcessor, for audio and video files
        self._state = "idle"  # idle | loading | ready | error
        self._error = ""
        self._thread = None

    def state(self):
        return self._state

    def error(self):
        return self._error

    def start_loading(self):
        if self._state != "idle":
            return
        self._state = "loading"
        self._thread = threading.Thread(target=self._load, daemon=True)
        self._thread.start()

    def wait_until_loaded(self, timeout=20):
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout)

    def _load(self):
        try:
            from caecus.services.engine import ASRService
            from caecus.processors.audio import AudioProcessor
            self._speech = AudioProcessor(ASRService())
            self._state = "ready"
        except Exception as exc:
            self._error = str(exc)
            self._state = "error"

    def session(self):
        """A new streaming transcription, for live dictation."""
        return self._get("audio").asr_service.new_session()

    def _get(self, kind):
        if kind in ("audio", "video"):
            if self._state != "ready":
                raise RuntimeError("The speech engine is not ready")
            return self._speech
        if kind not in self._processors:
            if kind == "document":
                from caecus.processors.document import DocumentProcessor
                self._processors[kind] = DocumentProcessor()
            elif kind == "image":
                from caecus.processors.image import ImageProcessor
                self._processors[kind] = ImageProcessor()
            else:
                raise ValueError(f"Unsupported file type: {kind}")
        return self._processors[kind]

    def convert(self, kind, path, progress, is_cancelled):
        return self._get(kind).process(path, progress_callback=progress, is_cancelled=is_cancelled)
