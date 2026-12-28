import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import sherpa_onnx

from caecus import config
from caecus.services import asr_settings
from caecus.services.text_format import TextFormatter, load_punctuation_model

log = logging.getLogger(__name__)


class StreamSession:
    """One transcription. Feed audio as it arrives; each pause finalises a punctuated sentence."""

    def __init__(self, recognizer, settings, formatter, sample_rate=16000, second_pass=None, worker=None):
        self._recognizer = recognizer
        self._second = second_pass  # OfflineRecognizer or None
        self._worker = worker  # one-thread executor the second pass runs on
        self._segment = []  # audio since the last endpoint, for the second pass
        self._stream = recognizer.create_stream()
        self._rate = sample_rate
        self._chunk = max(1, int(sample_rate * settings["feed_chunk_seconds"]))
        self._padding = int(sample_rate * settings["tail_padding_seconds"])
        self._endpoints = bool(settings["enable_endpoint"])
        self._dither = float(settings["dither"])
        self._rng = np.random.default_rng(0)  # fixed seed: the same file always gives the same text
        self._format = formatter
        self._sentences = []  # finished sentences: text, or (streaming text, Future of the second pass)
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

    def _refine(self, text, audio):
        """Second pass (worker thread): re-decode the finished segment with the non-streaming model."""
        stream = self._second.create_stream()
        stream.accept_waveform(self._rate, np.concatenate(audio))
        self._second.decode_stream(stream)
        result = stream.result
        better = (result.text if hasattr(result, "text") else str(result)).strip()
        return self._format.sentence(better or text)  # keep the streaming text if it heard nothing

    def _end_sentence(self, text):
        """Finalise a sentence. The second pass runs in the background, so listening never waits for it."""
        audio, self._segment, self._partial = self._segment, [], ""
        if not text:
            return
        if self._second is None:
            self._sentences.append(self._format.sentence(text))
        else:
            self._sentences.append((self._format.partial(text), self._worker.submit(self._refine, text, audio)))

    def _decode(self):
        recognizer, stream = self._recognizer, self._stream
        while recognizer.is_ready(stream):
            recognizer.decode_stream(stream)
        self._partial = self._raw()
        if self._endpoints and recognizer.is_endpoint(stream):
            self._end_sentence(self._partial)
            recognizer.reset(stream)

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
        self._end_sentence(self._raw())
        self._sentences = [s if isinstance(s, str) else s[1].result() for s in self._sentences]
        return self.text

    def cancel(self):
        """The text is not wanted any more: drop the second passes that have not started."""
        for sentence in self._sentences:
            if not isinstance(sentence, str):
                sentence[1].cancel()
        self._sentences, self._segment, self._partial = [], [], ""

    @property
    def text(self):
        """Finished sentences, plus the sentence being spoken (without an ending mark yet)."""
        parts = []
        for index, sentence in enumerate(self._sentences):
            if not isinstance(sentence, str):
                streaming_text, job = sentence
                if job.done():
                    sentence = self._sentences[index] = job.result()
                else:
                    sentence = streaming_text
            parts.append(sentence)
        if self._partial:
            parts.append(self._format.partial(self._partial))
        return " ".join(parts)


class ASRService:
    def __init__(
        self,
        model_dir_name: str = "asr",
    ):
        self.models_dir = config.MODELS_DIR
        self.model_dir = self.models_dir / model_dir_name

        if not self.model_dir.is_dir():
            raise FileNotFoundError(
                f"Model directory not found at: {self.model_dir}"
            )

        self.settings = cfg = asr_settings.load(self.models_dir)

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
        lm = self._lm_options(cfg, method)
        if lm:
            lm["lm_shallow_fusion"] = cfg["lm_shallow_fusion"]

        self.formatter = TextFormatter(
            cfg["punctuation"], load_punctuation_model(cfg["punctuation"], self.models_dir),
            models_dir=self.models_dir)
        self._worker = ThreadPoolExecutor(1, thread_name_prefix="second-pass")
        second_pass = self._worker.submit(self._load_second_pass, cfg["second_pass"])  # load both models at once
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
            **lm,
        )
        self.second_pass = second_pass.result()

    def _load_second_pass(self, sp):
        """The non-streaming recognizer for the second pass, or None when off or not installed."""
        if not sp["enabled"]:
            return None
        folder = self.models_dir / sp["dir"]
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
            **self._lm_options(sp, sp["decoding_method"]),
        )

    def _lm_options(self, cfg, method):
        """Language model arguments for one recognizer. Greedy search cannot use a language model."""
        if not cfg["lm"] or method != "modified_beam_search":
            return {}
        options = {"lm": str(self.models_dir / cfg["lm"]), "lm_scale": cfg["lm_scale"]}
        if cfg["lodr_fst"]:
            options.update(lodr_fst=str(self.models_dir / cfg["lodr_fst"]), lodr_scale=cfg["lodr_scale"])
        missing = [options[key] for key in ("lm", "lodr_fst") if key in options and not Path(options[key]).is_file()]
        if missing:  # the scales are only right for the full set of files
            log.warning("Recognising without the language model, missing: %s", ", ".join(missing))
            return {}
        return options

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
        return StreamSession(self.recognizer, self.settings, self.formatter,
                             second_pass=self.second_pass, worker=self._worker)


if __name__ == "__main__":  # python -m caecus.services.engine <audio or video file>: text and speed
    from caecus.processors.audio import AudioProcessor, probe

    started = time.perf_counter()
    service = ASRService()
    print(f"Loaded in {time.perf_counter() - started:.1f} s")
    for path in sys.argv[1:]:
        started = time.perf_counter()
        print(AudioProcessor(service).process(path))
        took, (_, length) = time.perf_counter() - started, probe(path)
        print(f"{path}: {took:.1f} s for {length or 0:.1f} s of audio")
