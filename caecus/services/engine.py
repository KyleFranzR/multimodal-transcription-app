import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import sherpa_onnx

from caecus.services import asr_settings
from caecus.services.text_format import TextFormatter, load_punctuation_model


class StreamSession:
    """One transcription. Feed audio as it arrives; each pause finalises a punctuated sentence."""

    def __init__(self, recognizer, settings, formatter, sample_rate=16000, second_pass=None):
        self._recognizer = recognizer
        self._second = second_pass  # OfflineRecognizer or None
        self._segment = []  # audio since the last endpoint, for the second pass
        self._stream = recognizer.create_stream()
        self._rate = sample_rate
        self._chunk = max(1, int(sample_rate * settings["feed_chunk_seconds"]))
        self._padding = int(sample_rate * settings["tail_padding_seconds"])
        self._endpoints = bool(settings["enable_endpoint"])
        self._dither = float(settings["dither"])
        self._rng = np.random.default_rng(0)  # fixed seed: the same file always gives the same text
        self._format = formatter
        self._sentences = []
        self._partial = ""

    def _add_dither(self, samples):
        """Add inaudible noise. The model invents words ("and then") in perfectly silent (all-zero) audio."""
        samples = np.asarray(samples, dtype=np.float32)
        if self._dither <= 0:
            return samples
        return samples + self._dither * self._rng.standard_normal(len(samples), dtype=np.float32)

    def _raw(self):
        result = self._recognizer.get_result(self._stream)
        return (result.text if hasattr(result, "text") else str(result)).strip()

    def _refine(self, text):
        """Second pass: re-decode the finished segment with the non-streaming model."""
        if self._second is None or not self._segment:
            return text
        audio = np.concatenate(self._segment)
        self._segment = []
        stream = self._second.create_stream()
        stream.accept_waveform(self._rate, audio)
        self._second.decode_stream(stream)
        result = stream.result
        better = (result.text if hasattr(result, "text") else str(result)).strip()
        return better or text  # keep the streaming text if the second pass heard nothing

    def _decode(self):
        recognizer, stream = self._recognizer, self._stream
        while recognizer.is_ready(stream):
            recognizer.decode_stream(stream)
        self._partial = self._raw()
        if self._endpoints and recognizer.is_endpoint(stream):
            if self._partial:
                self._sentences.append(self._format.sentence(self._refine(self._partial)))
            self._segment = []
            recognizer.reset(stream)
            self._partial = ""

    def feed(self, samples, is_cancelled=None):
        """samples: float32 mono in [-1, 1]. Fed in small pieces so endpoints are noticed promptly."""
        for start in range(0, len(samples), self._chunk):
            if is_cancelled is not None and is_cancelled():
                return
            piece = self._add_dither(samples[start:start + self._chunk])
            if self._second is not None:
                self._segment.append(piece)
            self._stream.accept_waveform(self._rate, piece)
            self._decode()

    def finish(self):
        """No more audio: flush the last words and return the whole text."""
        self._stream.accept_waveform(self._rate, self._add_dither(np.zeros(self._padding)))
        self._stream.input_finished()
        recognizer, stream = self._recognizer, self._stream
        while recognizer.is_ready(stream):
            recognizer.decode_stream(stream)
        last = self._raw()
        if last:
            self._sentences.append(self._format.sentence(self._refine(last)))
        self._segment = []
        self._partial = ""
        return self.text

    @property
    def text(self):
        """Finished sentences, plus the sentence being spoken (without an ending mark yet)."""
        parts = list(self._sentences)
        if self._partial:
            parts.append(self._format.partial(self._partial))
        return " ".join(parts)


class ASRService:
    def __init__(
        self,
        model_dir_name: str = "main",
    ):
        self.package_root = Path(__file__).resolve().parents[1]
        self.model_dir = self.package_root / "models" / model_dir_name

        if not self.model_dir.is_dir():
            raise FileNotFoundError(
                f"Model directory not found at: {self.model_dir}"
            )

        self.settings = cfg = asr_settings.load(self.model_dir)

        encoder_path = self._find_file(
            ["encoder.int8.onnx", "encoder.onnx", "*encoder*.onnx"]
        )
        decoder_path = self._find_file(
            ["decoder.int8.onnx", "decoder.onnx", "*decoder*.onnx"]
        )
        joiner_path = self._find_file(
            ["joiner.int8.onnx", "joiner.onnx", "*joiner*.onnx"]
        )
        tokens_path = self.model_dir / "tokens.txt"

        for file_path in (
            encoder_path,
            decoder_path,
            joiner_path,
            tokens_path,
        ):
            if not file_path.is_file():
                raise FileNotFoundError(f"Required model file missing: {file_path}")

        method = cfg["decoding_method"]
        extras = {}
        if cfg["hotwords_file"]:
            method = "modified_beam_search"  # hotwords do not work with greedy search
            extras.update(
                hotwords_file=self._path(cfg["hotwords_file"]),
                hotwords_score=cfg["hotwords_score"],
                modeling_unit=cfg["modeling_unit"],
                bpe_vocab=self._path(cfg["bpe_vocab"]),
            )
        if cfg["lm"]:
            method = "modified_beam_search"
            extras.update(lm=self._path(cfg["lm"]), lm_scale=cfg["lm_scale"])

        self.formatter = TextFormatter(
            cfg["punctuation"], load_punctuation_model(cfg["punctuation"], self.package_root / "models"),
            model_dir=self.model_dir)
        self.second_pass = self._load_second_pass(cfg["second_pass"])
        self.recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            encoder=str(encoder_path),
            decoder=str(decoder_path),
            joiner=str(joiner_path),
            tokens=str(tokens_path),
            num_threads=cfg["num_threads"],
            sample_rate=16000,
            feature_dim=cfg["feature_dim"],
            provider="cpu",
            decoding_method=method,
            max_active_paths=cfg["max_active_paths"],
            blank_penalty=cfg["blank_penalty"],
            enable_endpoint_detection=cfg["enable_endpoint"],
            rule1_min_trailing_silence=cfg["rule1_min_trailing_silence"],
            rule2_min_trailing_silence=cfg["rule2_min_trailing_silence"],
            rule3_min_utterance_length=cfg["rule3_min_utterance_length"],
            **extras,
        )

    def _load_second_pass(self, sp):
        """The non-streaming recognizer for the second pass, or None when off or not installed."""
        if not sp["enabled"]:
            return None
        folder = self.model_dir / sp["dir"]
        files = {
            "encoder": next(iter(sorted(folder.glob("encoder*.onnx"))), None),
            "decoder": next(iter(sorted(folder.glob("decoder*.onnx"))), None),
            "joiner": next(iter(sorted(folder.glob("joiner*.onnx"))), None),
            "tokens": folder / "tokens.txt",
        }
        if not folder.is_dir() or any(f is None or not f.is_file() for f in files.values()):
            return None
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            **{k: str(v) for k, v in files.items()},
            num_threads=sp["num_threads"],
            sample_rate=16000,
            feature_dim=self.settings["feature_dim"],
            decoding_method=sp["decoding_method"],
            max_active_paths=sp["max_active_paths"],
            blank_penalty=sp["blank_penalty"],
            provider="cpu",
        )

    def _path(self, name):
        return str(self.model_dir / name) if name else ""

    def _find_file(self, patterns: list) -> Path:
        for pattern in patterns:
            matches = list(self.model_dir.glob(pattern))
            if matches:
                return matches[0]

        raise FileNotFoundError(
            f"Could not find matching file pattern {patterns} "
            f"in {self.model_dir}"
        )

    def new_session(self) -> StreamSession:
        return StreamSession(self.recognizer, self.settings, self.formatter, second_pass=self.second_pass)

    def transcribe_file(self, audio_path: str) -> str:
        """Transcribe a WAV file."""
        audio_file = Path(audio_path)

        if not audio_file.is_file():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        samples, sample_rate = sf.read(str(audio_file), dtype="float32")

        if samples.ndim > 1:
            samples = samples.mean(axis=1)

        if sample_rate != 16000:
            raise ValueError(
                f"Expected 16000 Hz audio, received {sample_rate} Hz"
            )

        session = self.new_session()
        session.feed(samples)
        return session.finish()


if __name__ == "__main__":
    print("Initializing ASR Engine...")
    try:
        model_name = "main" if len(sys.argv) < 2 else sys.argv[1]
        asr = ASRService(model_dir_name=model_name)
        print(f"ASR Engine loaded successfully: {model_name}")

        if len(sys.argv) > 2:
            test_wav = sys.argv[2]
            print(f"\nTranscribing: {test_wav}")
            print(asr.transcribe_file(test_wav))

    except Exception as exc:
        print(f"\nInitialization failed: {exc}")
        raise
