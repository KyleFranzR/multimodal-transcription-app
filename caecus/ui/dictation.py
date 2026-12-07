"""Speech-to-text for a running recording. The audio is transcribed once, while it is recorded."""
import threading
import wave

import numpy as np

from caecus.ui.recorder import MAX_GAIN, RATE, TARGET_PEAK


class Dictation:
    """A worker thread only sets the attributes below; the UI reads them from its own timer."""

    def __init__(self, recorder, transcriber, language):
        self.recorder = recorder
        self.transcriber = transcriber
        self.language = language
        self.text = ""  # words recognised so far
        self.error = ""
        self.done = False  # True once the final text is in .text
        self._path = None  # the saved recording, set when recording stops
        self._stopped = threading.Event()
        self._cancelled = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def finish(self, path):
        """Recording has stopped: transcribe the part not heard yet, then set .done."""
        self._path = str(path)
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
        while self.transcriber.state(self.language) == "loading":
            if self._cancelled.wait(0.1):
                return
        if self._cancelled.is_set():
            return
        recognizer = self.transcriber.recognizer(self.language)  # raises if the model failed
        stream = recognizer.create_stream()
        heard = 0  # samples given to the recognizer
        loudest = 0.0

        while not self._stopped.wait(0.2):
            data = self.recorder.read_new().astype(np.float32)
            if data.size == 0:
                continue
            heard += data.size
            # Same boost as the saved recording, based on the loudest audio heard so far.
            loudest = max(loudest, float(np.percentile(np.abs(data), 99.5)))
            if loudest > 50:
                data = np.clip(data * min(MAX_GAIN, TARGET_PEAK / loudest), -32768, 32767)
            self._feed(recognizer, stream, data)

        # The saved file holds the same samples (already boosted), so continue where we left off.
        if self._cancelled.is_set():
            return
        with wave.open(self._path, "rb") as wav:
            wav.setpos(min(heard, wav.getnframes()))
            rest = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16).astype(np.float32)
        for start in range(0, rest.size, RATE):
            if self._cancelled.is_set():
                return
            self._feed(recognizer, stream, rest[start:start + RATE])
        stream.accept_waveform(RATE, np.zeros(RATE // 2, dtype=np.float32))  # or the last word is cut off
        stream.input_finished()
        self._decode(recognizer, stream)

    def _feed(self, recognizer, stream, samples):
        stream.accept_waveform(RATE, samples / 32768.0)
        self._decode(recognizer, stream)

    def _decode(self, recognizer, stream):
        while recognizer.is_ready(stream) and not self._cancelled.is_set():
            recognizer.decode_stream(stream)
        result = recognizer.get_result(stream)
        text = result.text if hasattr(result, "text") else str(result)
        self.text = text.strip()
