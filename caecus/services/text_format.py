"""Capitalisation and end punctuation for recognised sentences.

Works on any model output: text that is already capitalised or punctuated is left alone."""
import re

_PRONOUN_I = re.compile(r"(?<![\w-])i(?![\w-])")
_END_MARKS = ".?!…"


class TextFormatter:
    def __init__(self, cfg):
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
        text = self._start(text)
        if text[-1] not in _END_MARKS:
            first = re.sub(r"[^\w'-]", "", text.split()[0]).lower()
            mark = self.question if first in self.starters else self.end
            text += mark
        return text
