"""Capitalisation and punctuation for recognised sentences, in English and Filipino.

Works on any model output: text that is already capitalised or punctuated is left alone."""
import re
from pathlib import Path

_PRONOUN_I = re.compile(r"(?<![\w-])i(?![\w-])")
_WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")
_END_MARKS = ".?!…"
_BUILTIN_NAMES = Path(__file__).with_name("proper_nouns.txt")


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


def _read_names(path):
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise FileNotFoundError(f"Cannot read the proper nouns file {path}: {exc}") from exc
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


class TextFormatter:
    def __init__(self, cfg, punctuation_model=None, models_dir=None):
        self.model = punctuation_model
        self.skip_model = {w.lower() for w in cfg.get("skip_model_if_words", [])}
        self.enabled = bool(cfg.get("enabled", True))
        self.capitalize = bool(cfg.get("capitalize", True))
        self.fix_i = bool(cfg.get("fix_pronoun_i", True))
        self.end = cfg.get("end_punctuation", ".") or ""
        self.question = cfg.get("question_punctuation", "?") or ""
        words = lambda key: frozenset(w.lower() for w in cfg.get(key, []) if w)
        self.max_question_words = int(cfg.get("question_max_words", 16))
        self.q_skip, self.q_starters, self.q_anywhere = (
            words("question_skip_leading"), words("question_starters"), words("question_anywhere"))
        self.q_wh, self.q_wh_open, self.q_wh_follow = (
            words("question_wh"), words("question_wh_open"), words("question_wh_follow"))
        self.q_aux, self.q_aux_noun, self.q_neg = (
            words("question_aux"), words("question_aux_noun"), words("question_negative_aux"))
        self.q_subjects, self.q_determiners = words("question_subjects"), words("question_determiners")
        self.q_tag = None
        if self.q_neg and self.q_subjects:
            self.q_tag = re.compile(r"(?:%s) (?:%s)$" % (
                "|".join(map(re.escape, self.q_neg)), "|".join(map(re.escape, self.q_subjects))))
        self.exclaim_words = words("exclamation_words")
        self.exclaim_max = int(cfg.get("exclamation_max_words", 6))
        self.exclaim = cfg.get("exclamation_punctuation", "!") or ""
        self.comma_before = words("comma_before")
        self.comma_initial = sorted(
            {tuple(_WORD.findall(p.lower())) for p in cfg.get("comma_after_initial", []) if p}, key=len,
            reverse=True)

        names = list(cfg.get("proper_nouns", []))
        if cfg.get("builtin_proper_nouns", True):
            names += _read_names(_BUILTIN_NAMES)
        if cfg.get("proper_nouns_file"):
            names += _read_names(Path(models_dir or ".") / cfg["proper_nouns_file"])
        self._names = {}  # first word -> phrases (as word tuples) starting with it, longest first
        for name in names:
            words = tuple(w.lower() for w in _WORD.findall(name))
            if words:
                self._names.setdefault(words[0], []).append(words)
        for phrases in self._names.values():
            phrases.sort(key=len, reverse=True)

    # ---- steps ----------------------------------------------------------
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

    def _capitalize_names(self, text):
        if not self._names:
            return text
        found = list(_WORD.finditer(text))
        low = [m.group().lower() for m in found]
        out, last, i = [], 0, 0
        while i < len(found):
            hit = 0
            for phrase in self._names.get(low[i], ()):
                n = len(phrase)
                if tuple(low[i:i + n]) == phrase and all(
                        text[found[j].end():found[j + 1].start()] == " " for j in range(i, i + n - 1)):
                    hit = n
                    break
            if hit:
                for j in range(i, i + hit):
                    m = found[j]
                    out.append(text[last:m.start()])
                    out.append(m.group()[:1].upper() + m.group()[1:])
                    last = m.end()
                i += hit
            else:
                i += 1
        out.append(text[last:])
        return "".join(out)

    def _add_commas(self, text):
        found = list(_WORD.finditer(text))
        low = [m.group().lower().replace("’", "'") for m in found]
        inserts = []  # positions that get a comma
        for phrase in self.comma_initial:  # "Yes, I know." / "Of course, ..."
            n = len(phrase)
            if len(found) > n and tuple(low[:n]) == phrase:
                end = found[n - 1].end()
                if text[end:end + 1] == " ":
                    inserts.append(end)
                break
        if self.comma_before:
            for index, m in enumerate(found):
                if index >= 2 and low[index] in self.comma_before:
                    before = text[:m.start()].rstrip()
                    if before and before[-1] not in ",;:.?!" and text[m.start() - 1] == " ":
                        inserts.append(len(before))
        for position in sorted(set(inserts), reverse=True):
            text = text[:position] + "," + text[position:]
        return text

    def _is_question(self, text):
        toks = [w.lower().replace("’", "'") for w in _WORD.findall(text)]
        if self.q_anywhere.intersection(toks):
            return True
        while toks and toks[0] in self.q_skip and len(toks) > 1:
            toks = toks[1:]
        if not toks:
            return False
        if len(toks) <= self.max_question_words:
            first, second = toks[0], (toks[1] if len(toks) > 1 else "")
            if first in self.q_starters:
                return True
            wh, contracted = first, False
            for suffix in ("'s", "'re", "'d", "'ll", "'ve"):
                if first.endswith(suffix) and first[:-len(suffix)] in self.q_wh:
                    wh, contracted = first[:-len(suffix)], True
            if wh in self.q_wh:
                if contracted:
                    return True
                if second in self.q_subjects or not second:
                    return False  # "what i want is...", "where he lives"
                return (wh in self.q_wh_open or second in self.q_aux or second in self.q_wh_follow
                        or any(t in self.q_aux for t in toks[2:4]))
            if first in self.q_aux:
                return second in self.q_subjects or (first in self.q_aux_noun and second in self.q_determiners)
            if first in self.q_neg:
                return second in self.q_subjects
        return bool(self.q_tag and self.q_tag.search(" ".join(toks)))  # "..., isn't it"

    def _is_exclamation(self, text):
        toks = _WORD.findall(text)
        return bool(toks) and len(toks) <= self.exclaim_max and toks[0].lower() in self.exclaim_words

    # ---- public ---------------------------------------------------------
    def partial(self, text):
        """A sentence still being spoken: capitalised, with no ending mark yet."""
        return self._capitalize_names(self._start(text)) if self.enabled else text

    def sentence(self, text):
        """A finished sentence."""
        text = text.strip()
        if not text or not self.enabled:
            return text
        if self.model is not None and not self.skip_model.intersection(w.lower() for w in _WORD.findall(text)):
            text = self.model.add_punctuation_with_case(text).strip() or text
        text = self._add_commas(self._capitalize_names(self._start(text)))
        if text[-1] not in _END_MARKS:
            if self.question and self._is_question(text):
                text += self.question
            elif self.exclaim and self._is_exclamation(text):
                text += self.exclaim
            else:
                text += self.end
        return text
