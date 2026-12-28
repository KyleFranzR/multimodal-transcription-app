"""Says "Transcription complete" or "Text ready" and reads text aloud, offline.

Two voices share the work, because neither is clear in both languages: one for Filipino sentences, one for
English and mixed sentences and for numbers. Each is loaded the first time it is needed.
"""
import logging
import re
import shutil
import struct
import subprocess
import threading
import time
import unicodedata
import wave

import numpy as np

from caecus import config

log = logging.getLogger(__name__)

SETTINGS = {
    "num_threads": 2,
    "speed": 1.0,  # larger is faster
    "steps": 5,  # English voice: fewer is faster, more sounds better
    "speaker": 8,  # English voice, 0 to 9; 8 is about as deep as the Filipino voice
    "lead_seconds": 0.1,  # silence first; raise it if the speaker misses the start of the announcement
    "ahead_seconds": 12,  # how much speech to prepare before it is played
}
RATE = 44100
# Said before the text. They are recorded, so they play without a voice loaded.
TRANSCRIPTION_COMPLETE = config.PACKAGE_DIR / "sounds" / "transcription_complete.wav"  # for files
TEXT_READY = config.PACKAGE_DIR / "sounds" / "text_ready.wav"  # for dictated and typed text
FIRST = 60  # the first sentence is split at a comma after this many characters, so that reading starts sooner
LONGEST = 220  # characters given to a voice at once; longer sentences are split at a comma or a space
_ENGLISH_FILES = {
    "duration_predictor": "duration_predictor.int8.onnx", "text_encoder": "text_encoder.int8.onnx",
    "vector_estimator": "vector_estimator.int8.onnx", "vocoder": "vocoder.int8.onnx",
    "tts_json": "tts.json", "unicode_indexer": "unicode_indexer.bin", "voice_style": "voice.bin",
}

# ---- Choosing a voice ----
_WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")
# How native Filipino words are built: syllables of consonant + vowel + consonant,
# without "ee", "tt" and so on.
_CONSONANT = r"(?:ng|ts|[bdghklmnñprstwy])"
_NATIVE = re.compile(rf"(?!.*(?:ee|ea|ou|([bdklmnprst])\1))(?:{_CONSONANT}?[rlwy]?[aeiou]{_CONSONANT}?)+|mga|ng|'?[ty]",
                     re.IGNORECASE)
_FILIPINO = set("ang ng mga sa na ay at si ni kay ko mo ka ako ikaw siya kami tayo kayo sila po opo hindi oo ito iyan "
                "iyon yung yun nang kung para pero may mayroon wala ba nga lang din rin namin natin niya nila ninyo "
                "amin atin kanya kanila ano sino saan bakit paano kasi dahil naman pa".split())
_ENGLISH = set("a an the i you he she it we they me him her us them my your his our their is are was were am be been "
               "do does did have has had to of in on at by for from with and or but not no yes so if as this that go "
               "one two ten name same time date make made take like home more here there some come are were side line "
               "use used men man get got let up under put sit run set see too tell read need keep".split())


def _plain(text):
    """Without accents (except ñ), which neither the word lists nor the Filipino voice know."""
    text = unicodedata.normalize("NFD", text.replace("’", "'"))
    text = re.sub(r"(?<![nN])\u0303|[\u0300-\u0302\u0304-\u036f]", "", text)
    return unicodedata.normalize("NFC", text)


def is_filipino(sentence):
    """Whether the Filipino voice can read it. It cannot read numbers or English words."""
    if re.search(r"\d", sentence):
        return False
    words = _WORD.findall(_plain(sentence))
    for number, word in enumerate(words):
        if number and word[0].isupper():
            continue  # a name
        if not all(_NATIVE.fullmatch(part) for part in re.split(r"['’-]", word) if part):
            return False
    lower = [word.lower() for word in words]
    return sum(word in _FILIPINO for word in lower) >= sum(word in _ENGLISH for word in lower)


_NOT_AN_END = re.compile(r"^\W*(?:\d{1,3}|[a-z])\.$|\b(?:[A-ZÑ]|Mr|Mrs|Ms|Dr|Dra|G|Gng|Bb|Sta?|Atty|Engr)\.$")


def split_text(text):
    """[(sentence, pause after it in seconds)]"""
    pieces = []
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = re.sub(r"[ \t]*\n[ \t]*(?=[^\W\d_A-ZÑ])", " ", paragraph)  # a line that goes on below
        sentences = [part.strip() for part in re.split(r"(?<=[.!?…])[\"'”’)]*\s+|\n+", paragraph)]
        sentences = [part for part in sentences if re.search(r"\w", part)]
        for number in range(len(sentences) - 1, 0, -1):  # "1." and "Dr." belong to what follows
            if _NOT_AN_END.search(sentences[number - 1]):
                sentences[number - 1:number + 1] = [" ".join(sentences[number - 1:number + 1])]
        for number, sentence in enumerate(sentences, start=1):
            parts = _shorten(sentence)
            pieces += [(part, 0.1) for part in parts[:-1]]
            pieces.append((parts[-1], 0.6 if number == len(sentences) else 0.3))
    if pieces and len(pieces[0][0]) > FIRST:
        sentence, pause = pieces[0]
        cut = re.search(r"[,;:]\s", sentence[FIRST // 3:])
        if cut:
            cut = FIRST // 3 + cut.end()
            pieces[:1] = [(sentence[:cut].strip(), 0.1), (sentence[cut:].strip(), pause)]
    return pieces


def _shorten(sentence):
    parts = []
    while len(sentence) > LONGEST:
        cut = max(sentence.rfind(mark, LONGEST // 3, LONGEST) for mark in (", ", "; ", ": "))
        if cut < 0:
            cut = sentence.rfind(" ", 1, LONGEST)
        cut = LONGEST if cut < 0 else cut + 1
        parts.append(sentence[:cut].strip())
        sentence = sentence[cut:].strip()
    return [part for part in parts + [sentence] if part]


# ---- Voices ----

def _create(**voice):
    import sherpa_onnx

    return sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(num_threads=SETTINGS["num_threads"], **voice)))


def _load_filipino(folder):
    import sherpa_onnx

    voice = _create(vits=sherpa_onnx.OfflineTtsVitsModelConfig(
        model=str(folder / "model.onnx"), tokens=str(folder / "tokens.txt")))
    # It has no signs for punctuation, and would print a warning for each one.
    return lambda text: voice.generate(" ".join(_WORD.findall(_plain(text))), speed=SETTINGS["speed"])


def _load_english(folder):
    import sherpa_onnx

    voice = _create(supertonic=sherpa_onnx.OfflineTtsSupertonicModelConfig(
        **{key: str(folder / name) for key, name in _ENGLISH_FILES.items()}))

    def speak(text):
        options = sherpa_onnx.GenerationConfig()
        options.sid, options.num_steps, options.speed = SETTINGS["speaker"], SETTINGS["steps"], SETTINGS["speed"]
        words = {word.lower() for word in _WORD.findall(text)}
        # It does not know Filipino. Mixed sentences came out clearest when read as Indonesian, a related language.
        options.extra["lang"] = "id" if words & (_FILIPINO - _ENGLISH - {"may", "at", "para", "pa"}) else "en"
        return voice.generate(text, options)

    return speak


_VOICES = {"filipino": (_load_filipino, ("model.onnx", "tokens.txt")),
           "english": (_load_english, tuple(_ENGLISH_FILES.values()))}


def installed_voices():
    folder = config.MODELS_DIR / "tts"
    return [name for name, (_, files) in _VOICES.items() if all((folder / name / f).is_file() for f in files)]


def _to_output(samples, rate):
    """Resample to RATE and bring both voices to the same loudness."""
    samples = np.asarray(samples, dtype=np.float32)
    if len(samples) < 2:
        return np.zeros(0, dtype=np.float32)
    if rate != RATE:
        length = round(len(samples) * RATE / rate)
        spectrum = np.fft.rfft(samples)
        full = np.zeros(length // 2 + 1, dtype=spectrum.dtype)
        used = min(len(full), len(spectrum))
        full[:used] = spectrum[:used]
        samples = np.fft.irfft(full, length).astype(np.float32) * (length / len(samples))
    loudness, peak = float(np.sqrt(np.mean(samples ** 2))), float(np.abs(samples).max())
    return samples * min(0.09 / loudness, 0.95 / peak) if peak > 0 else samples


class _FfplayPlayer:
    """Plays sound while it is still being made, through ffplay like the audio preview."""

    def __init__(self):
        self._process = subprocess.Popen(
            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-probesize", "32", "-analyzeduration", "0",
             "-f", "wav", "-i", "-"],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._ends = time.monotonic()
        self._pipe(b"RIFF" + struct.pack("<I", 0xFFFFFFFF) + b"WAVEfmt "
                   + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16)
                   + b"data" + struct.pack("<I", 0xFFFFFFFF))  # the length is not known yet

    def _pipe(self, data):
        self._process.stdin.write(data)
        self._process.stdin.flush()

    def write(self, samples):
        self._pipe((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
        self._ends = max(self._ends, time.monotonic()) + len(samples) / RATE

    def remaining(self):
        return self._ends - time.monotonic()

    def finish(self):
        """Let it play to the end."""
        self._process.stdin.close()
        self._process.wait(timeout=max(0.0, self.remaining()) + 10)

    def kill(self):
        if self._process.poll() is None:
            self._process.kill()

    def close(self):
        self.kill()


class _DevicePlayer:
    """The same through sounddevice, for a computer without ffplay."""

    def __init__(self):
        import sounddevice

        self._waiting, self._lock = [], threading.Lock()
        self._ends = time.monotonic()
        self._stream = sounddevice.OutputStream(samplerate=RATE, channels=1, dtype="float32", latency="high",
                                                callback=self._fill)
        self._stream.start()

    def _fill(self, out, frames, _time, _status):
        out[:] = 0
        done = 0
        with self._lock:
            while self._waiting and done < frames:
                part = self._waiting[0][:frames - done]
                out[done:done + len(part), 0] = part
                done += len(part)
                self._waiting[0] = self._waiting[0][len(part):]
                if not len(self._waiting[0]):
                    self._waiting.pop(0)

    def write(self, samples):
        with self._lock:
            self._waiting.append(np.clip(samples, -1, 1))
        self._ends = max(self._ends, time.monotonic()) + len(samples) / RATE

    def remaining(self):
        return self._ends - time.monotonic()

    def finish(self):
        while self._waiting or self.remaining() > -self._stream.latency:
            if self._stream.closed or self.remaining() < -10:
                return
            time.sleep(0.05)

    def kill(self):
        with self._lock:
            self._waiting.clear()
        self._ends = 0.0

    def close(self):
        self._stream.close()


def _new_player():
    return _FfplayPlayer() if shutil.which("ffplay") else _DevicePlayer()


class ReadAloud:
    """start() and stop() return at once; the work is done in a thread."""

    def __init__(self, player=_new_player):
        self._new_player = player
        self._voices = {}
        self._voice_lock = threading.Lock()  # one sentence at a time, also when a new reading replaces an old one
        self._stop = threading.Event()
        self._player = None
        self._thread = None
        self._loader = None
        self._closed = False
        self.error = ""

    @property
    def reading(self):
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    def preload(self, after=None):
        """Load the voices in the background, so that the first reading starts sooner. after() is waited for first."""
        def load():
            try:
                if after is not None:
                    after()
                for name in installed_voices():
                    with self._voice_lock:
                        if self._closed:
                            return
                        self._voice(name)
            except Exception as exc:
                log.warning("Could not load the voices: %s", exc)

        self._loader = threading.Thread(target=load, daemon=True)
        self._loader.start()

    def _voice(self, name):
        if name not in self._voices:
            self._voices[name] = _VOICES[name][0](config.MODELS_DIR / "tts" / name)
        return self._voices[name]

    def start(self, text, notice=None):
        """Read text, after one of the recorded notices if given."""
        self.stop()
        self.error, self._stop = "", threading.Event()
        self._thread = threading.Thread(target=self._run, args=(text, notice, self._stop), daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        player = self._player
        if player is not None:
            player.kill()

    def close(self, timeout=10):
        """Stop, and wait for the sentence being prepared: exiting in the middle of it could crash."""
        self.stop()
        self._closed = True
        for thread in (self._thread, self._loader):
            if thread is not None:
                thread.join(timeout)

    def _run(self, text, notice, stop):
        player = None
        try:
            player = self._player = self._new_player()
            lead = np.zeros(int(SETTINGS["lead_seconds"] * RATE), dtype=np.float32)
            player.write(np.concatenate([lead, _read_notice(notice)]) if notice and notice.is_file() else lead)
            for sentence, pause in split_text(text):
                while player.remaining() > SETTINGS["ahead_seconds"] and not stop.wait(0.2):
                    pass
                if stop.is_set():
                    return
                samples = self._speak(sentence, stop)
                if stop.is_set():
                    return
                player.write(np.concatenate([samples, np.zeros(int(pause * RATE), dtype=np.float32)]))
            player.finish()
        except Exception as exc:  # no sound must never stop the app
            if not stop.is_set():
                self.error = str(exc) or type(exc).__name__
                log.warning("Could not read aloud: %s", self.error)
        finally:
            if player is not None:
                player.close()

    def _speak(self, sentence, stop):
        installed = installed_voices()
        if not installed:
            raise RuntimeError("the voices are not in caecus/models/tts/")
        wanted = "filipino" if is_filipino(sentence) else "english"
        name = wanted if wanted in installed else installed[0]
        with self._voice_lock:
            if stop.is_set():
                return np.zeros(0, dtype=np.float32)
            sound = self._voice(name)(sentence)
        return _to_output(sound.samples, sound.sample_rate)


def _read_notice(path):
    with wave.open(str(path), "rb") as file:
        samples = np.frombuffer(file.readframes(file.getnframes()), dtype="<i2").astype(np.float32) / 32768
    return np.concatenate([samples, np.zeros(int(0.25 * RATE), dtype=np.float32)])
