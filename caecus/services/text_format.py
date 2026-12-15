"""Capitalisation and end punctuation for recognised sentences.

Works on any model output: text that is already capitalised or punctuated is left alone."""
import re
from pathlib import Path

_PRONOUN_I = re.compile(r"(?<![\w-])i(?![\w-])")
_END_MARKS = ".?!…"


def load_punctuation_model(cfg, models_root):
    """The optional sherpa-onnx punctuation and casing model, or None when not configured."""
    name = cfg.get("model_dir", "")
    if not (cfg.get("enabled", True) and name):
        return None
    import sherpa_onnx
    folder = Path(name)
    if not folder.is_absolute():
        folder = Path(models_root) / folder
    model = next((p for p in (folder / "model.int8.onnx", folder / "model.onnx") if p.is_file()), None)
    vocab = folder / "bpe.vocab"
    if model is None or not vocab.is_file():
        raise FileNotFoundError(f"Punctuation model needs model.int8.onnx and bpe.vocab in: {folder}")
    config = sherpa_onnx.OnlinePunctuationConfig(model_config=sherpa_onnx.OnlinePunctuationModelConfig(
        cnn_bilstm=str(model), bpe_vocab=str(vocab), num_threads=int(cfg.get("model_num_threads", 1))))
    return sherpa_onnx.OnlinePunctuation(config)


class TextFormatter:
    def __init__(self, cfg, punctuation_model=None):
        self.model = punctuation_model
        self.skip_model = {w.lower() for w in cfg.get("skip_model_if_words", [])}
        self.enabled = bool(cfg.get("enabled", True))
        self.capitalize = bool(cfg.get("capitalize", True))
        self.fix_i = bool(cfg.get("fix_pronoun_i", True))
        self.end = cfg.get("end_punctuation", ".") or ""
        self.question = cfg.get("question_punctuation", "?") or ""
        self.starters = {w.lower() for w in cfg.get("question_starters", []) if w}

    def _start(self, text):
        text = " ".join(text.split())
        if self.fix_i:
            text = _PRONOUN_I.sub("I", text)
        if self.capitalize:
            for i, ch in enumerate(text):
                if ch.isalpha():
                    text = text[:i] + ch.upper() + text[i + 1:]
                    break
        return text

    def partial(self, text):
        """A sentence still being spoken: capitalised, with no ending mark yet."""
        return self._start(text) if self.enabled else text

    def sentence(self, text):
        """A finished sentence."""
        text = text.strip()
        if not text or not self.enabled:
            return text
        if self.model is not None and not self.skip_model.intersection(re.findall(r"[^\W\d_]+", text.lower())):
            text = self.model.add_punctuation_with_case(text).strip() or text
        text = self._start(text)
        if text[-1] not in _END_MARKS:
            first = re.sub(r"[^\w'-]", "", text.split()[0]).lower()
            mark = self.question if first in self.starters else self.end
            text += mark
        return text
