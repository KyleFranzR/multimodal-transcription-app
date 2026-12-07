"""Speech-to-text for a running recording: live words first, then a final pass on the saved audio."""
import threading
import time

import numpy as np

from caecus.ui.recorder import MAX_GAIN, RATE, TARGET_PEAK


class Dictation:
    """Worker threads only set the attributes below; the UI reads them from its own timer."""

    def __init__(self, recorder, transcriber, language):
        self.recorder = recorder
        self.transcriber = transcriber
        self.language = language
        self.text = ""  # words recognised so far
        self.error = ""
        self.done = False  # True once the final text is in .text
        self._stopped = threading.Event()
        self._cancelled = threading.Event()
        self._live = threading.Thread(target=self._run_live, daemon=True)
        self._live.start()

    def _wait_for_engine(self, stop_event):
        while self.transcriber.state(self.language) == "loading" and not stop_event.is_set():
            time.sleep(0.1)
        return self.transcriber.state(self.language) == "ready"

    def _run_live(self):
        # Audio captured while the model is still loading stays in the recorder and is read afterwards.
        if not self._wait_for_engine(self._stopped):
            return
        try:
            recognizer = self.transcriber.recognizer(self.language)
            stream = recognizer.create_stream()
            loudest = 0.0
            while not self._stopped.wait(0.1):
                data = self.recorder.read_new().astype(np.float32)
                if data.size == 0:
                    continue
                # Same boost as the saved recording, based on the loudest audio heard so far.
                loudest = max(loudest, float(np.percentile(np.abs(data), 99.5)))
                if loudest > 50:
                    data = np.clip(data * min(MAX_GAIN, TARGET_PEAK / loudest), -32768, 32767)
                stream.accept_waveform(RATE, data / 32768.0)
                while recognizer.is_ready(stream) and not self._stopped.is_set():
                    recognizer.decode_stream(stream)
                result = recognizer.get_result(stream)
                text = result.text if hasattr(result, "text") else str(result)
                self.text = text.strip()
        except Exception as exc:
            self.error = str(exc)  # the final pass may still succeed

    def finish(self, path):
        """Stop the live pass and transcribe the whole saved recording in the background."""
        self._stopped.set()
        threading.Thread(target=self._run_final, args=(str(path),), daemon=True).start()

    def _run_final(self, path):
        try:
            self._live.join()
            if not self._wait_for_engine(self._cancelled):
                raise RuntimeError(self.transcriber.error(self.language) or "Speech engine not ready")
            text = self.transcriber.convert("audio", path, None, self._cancelled.is_set,
                                            language=self.language)
            self.text = text or self.text
            self.error = ""
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.done = True

    def cancel(self):
        self._cancelled.set()
        self._stopped.set()
