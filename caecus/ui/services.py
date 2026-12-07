"""Bridge between the UI and the processors (contract: process(path, progress_callback, is_cancelled) -> str)."""
import sys
import threading
from pathlib import Path

# The processors still do `import config`; make that resolvable without touching them.
_PKG_DIR = str(Path(__file__).resolve().parents[1])
if _PKG_DIR not in sys.path:
    sys.path.insert(0, _PKG_DIR)

# Speech language shown in the UI -> model folder inside caecus/models/
LANGUAGES = {"Filipino": "filipino", "English": "english"}
DEFAULT_LANGUAGE = "Filipino"


def load_language():
    """Return the saved speech language, or the default."""
    try:
        from caecus.ui import recorder
        saved = recorder.load_setting("language", DEFAULT_LANGUAGE)
    except Exception:
        saved = DEFAULT_LANGUAGE
    return saved if saved in LANGUAGES else DEFAULT_LANGUAGE


def save_language(language):
    try:
        from caecus.ui import recorder
        recorder.save_setting("language", language)
    except Exception:
        pass


class Transcriber:
    """Runs the processors. Each speech language has its own model, loaded once in the background."""

    def __init__(self):
        self._processors = {}  # document / image processors
        self._speech = {}  # language -> {"audio": AudioProcessor, "video": VideoProcessor}
        self._states = {}  # language -> idle | loading | ready | error
        self._errors = {}
        self._threads = {}

    # The default language's state, used by the app's start-up status checks.
    @property
    def asr_state(self):
        return self.state(DEFAULT_LANGUAGE)

    @property
    def asr_error(self):
        return self.error(DEFAULT_LANGUAGE)

    def state(self, language=DEFAULT_LANGUAGE):
        return self._states.get(language, "idle")

    def error(self, language=DEFAULT_LANGUAGE):
        return self._errors.get(language, "")

    def start_loading(self, language=DEFAULT_LANGUAGE):
        if language not in LANGUAGES:
            raise ValueError(f"Unsupported language: {language}")
        if self.state(language) != "idle":
            return
        self._states[language] = "loading"
        thread = threading.Thread(target=self._load, args=(language,), daemon=True)
        self._threads[language] = thread
        thread.start()

    def wait_until_loaded(self, timeout=20):
        for thread in list(self._threads.values()):
            if thread.is_alive():
                thread.join(timeout)

    def _load(self, language):
        try:
            from caecus.services.engine import ASRService
            from caecus.processors.audio import AudioProcessor
            from caecus.processors.video import VideoProcessor
            asr = ASRService(model_dir_name=LANGUAGES[language])
            self._speech[language] = {
                "audio": AudioProcessor(asr_service=asr),
                "video": VideoProcessor(asr_service=asr),
            }
            self._states[language] = "ready"
        except Exception as exc:
            self._errors[language] = str(exc)
            self._states[language] = "error"

    def recognizer(self, language):
        """The loaded speech recognizer, for live dictation."""
        return self._get("audio", language).asr_service.recognizer

    def _get(self, kind, language):
        if kind in ("audio", "video"):
            if self.state(language) != "ready":
                raise RuntimeError(f"The {language} speech engine is not ready")
            return self._speech[language][kind]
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

    def convert(self, kind, path, progress, is_cancelled, language=DEFAULT_LANGUAGE):
        return self._get(kind, language).process(path, progress_callback=progress, is_cancelled=is_cancelled)
