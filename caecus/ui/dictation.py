"""Speech-to-text for a running recording. The audio is transcribed once, while it is recorded."""
import threading

import numpy as np

from caecus.ui.recorder import MAX_GAIN, TARGET_PEAK


class Dictation:
    """A worker thread only sets the attributes below; the UI reads them from its own timer."""

    def __init__(self, recorder, transcriber):
        self.recorder = recorder
        self.transcriber = transcriber
        self.text = ""  # sentences so far, punctuated; the last one may still be growing
        self.error = ""
        self.done = False  # True once the final text is in .text
        self._stopped = threading.Event()
        self._cancelled = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def finish(self):
        """Recording has stopped: transcribe the part not heard yet, then set .done."""
        self._stopped.set()

    def cancel(self):
        self._cancelled.set()
        self._stopped.set()

    def _run(self):
        try:
            self._transcribe()
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.done = True

    def _transcribe(self):
        # Audio captured while the model is still loading stays in the recorder and is read afterwards.
        while self.transcriber.state() == "loading":
            if self._cancelled.wait(0.1):
                return
        if self._cancelled.is_set():
            return
        session = self.transcriber.session()  # raises if the model failed
        heard = 0  # samples given to the recognizer
        loudest = 0.0

        def feed(data):
            nonlocal loudest
            data = data.astype(np.float32)
            # Volume boost based on the loudest audio heard so far, the same for live and leftover audio.
            loudest = max(loudest, float(np.percentile(np.abs(data), 99.5)))
            if loudest > 50:
                data = np.clip(data * min(MAX_GAIN, TARGET_PEAK / loudest), -32768, 32767)
            session.feed(data / 32768.0, self._cancelled.is_set)
            self.text = session.text

        while not self._stopped.wait(0.2):
            data = self.recorder.read_new()
            if data.size:
                heard += data.size
                feed(data)

        if self._cancelled.is_set():
            session.cancel()
            return
        rest = self.recorder.last_audio()[heard:]  # what was recorded after the last read
        if rest.size:
            feed(rest)
        if not self._cancelled.is_set():
            self.text = session.finish()
