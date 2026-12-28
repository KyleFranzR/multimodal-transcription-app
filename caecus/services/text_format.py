"""Capital letters and punctuation for recognised sentences, in English and Filipino.

The word lists are in punctuation_rules.py and the names in proper_nouns.txt.
Works on any model output: text that is already capitalised or punctuated is left alone."""
import re
from pathlib import Path

_PRONOUN_I = re.compile(r"(?<![\w-])i(?![\w-])")
_WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")
_LETTERS = re.compile(r"[^\W\d_]+")  # the parts of "mag-ingles" and "tom's"
_END_MARKS = ".?!…"
_BUILTIN_NAMES = Path(__file__).with_name("proper_nouns.txt")
_CONTRACTIONS = ("'s", "'re", "'d", "'ll", "'ve", "'m")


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
    return [name.strip() for line in lines if not line.lstrip().startswith("#")
            for name in line.split(",") if name.strip()]


def _base(word):
    """The word without an English contraction: "what's" -> "what"."""
    for ending in _CONTRACTIONS:
        if word.endswith(ending):
            return word[:-len(ending)]
    return word


class _Names:
    """Finds the names of the list in a sentence."""

    def __init__(self, names):
        self._phrases = {}  # first part -> [(lower-case parts, parts as written)], longest first
        for name in names:
            parts = _LETTERS.findall(name)
            if parts:
                if name == name.lower():
                    parts = [part.capitalize() for part in parts]
                low = tuple(part.lower() for part in parts)
                self._phrases.setdefault(low[0], []).append((low, parts))
        for phrases in self._phrases.values():
            phrases.sort(key=lambda phrase: len(phrase[0]), reverse=True)

    def match(self, low, i):
        """The longest name that starts at word part i, as it should be written, or None."""
        for phrase, written in self._phrases.get(low[i], ()):
            if tuple(low[i:i + len(phrase)]) == phrase:
                return written
        return self._with_ending(low[i])

    def _with_ending(self, word):
        """One name with an ending: Germans, Pilipinong, Luzong."""
        for ending in ("ng", "g", "s"):
            stem = word[:-len(ending)]
            if word.endswith(ending) and len(stem) >= 5:
                if ending == "g" and not stem.endswith("n") or ending == "ng" and stem[-1] not in "aeiou":
                    continue
                for phrase, written in self._phrases.get(stem, ()):
                    if len(phrase) == 1:
                        return [written[0] + ending]
        return None


class TextFormatter:
    def __init__(self, cfg, punctuation_model=None, models_dir=None):
        self.model = punctuation_model
        self.enabled = bool(cfg.get("enabled", True))
        self.capitalize = bool(cfg.get("capitalize", True))
        self.fix_i = bool(cfg.get("fix_pronoun_i", True))
        self.end = cfg.get("end_punctuation", ".") or ""
        self.question = cfg.get("question_punctuation", "?") or ""
        self.exclaim = cfg.get("exclamation_punctuation", "!") or ""
        self.exclaim_max = int(cfg.get("exclamation_max_words", 6))

        def words(key):
            return frozenset(word.lower() for word in cfg.get(key, []) if word)

        def phrases(key):  # longest first, so that "even if" is found before "even"
            found = {tuple(_WORD.findall(phrase.lower())) for phrase in cfg.get(key, []) if phrase}
            return sorted(found - {()}, key=len, reverse=True)

        self.skip_model = words("skip_model_if_words")
        self.q_skip, self.q_starters, self.q_particles = (
            words("question_skip_leading"), words("question_starters"), words("question_particles"))
        self.q_phrases, self.q_tags = phrases("question_phrases"), phrases("question_tags")
        self.q_prepositions, self.q_reported = words("question_prepositions"), words("reported_question")
        self.q_tags_filipino, self.q_requests = phrases("question_tags_filipino"), phrases("question_tag_requests")
        self.q_wh_prepositions, self.called = words("question_wh_prepositions"), words("called")
        self.q_wh, self.q_wh_follow = words("question_wh"), words("question_wh_follow")
        self.q_aux, self.q_neg, self.q_aux_always = (
            words("question_aux"), words("question_negative_aux"), words("question_aux_always"))
        self.q_subjects, self.q_determiners = words("question_subjects"), words("question_determiners")
        self.q_not_after, self.q_tag_subjects = words("not_question_after"), words("question_tag_subjects")
        self.x_words, self.x_alone = words("exclamation_words"), words("exclamation_alone")
        self.x_phrases = phrases("exclamation_phrases")
        self.x_qualities = words("exclamation_qualities")
        self.c_initial, self.greetings = phrases("comma_after_initial"), set(phrases("greetings"))
        self.c_enclitics, self.c_not_before = words("comma_enclitics"), words("comma_not_before")
        self.c_only_clause, self.greeted = set(phrases("comma_only_before_clause")), words("greeted")
        self.c_before, self.c_before_clause = words("comma_before"), words("comma_before_clause")
        self.c_not_after, self.c_final = words("comma_not_after"), words("comma_before_final")
        self.c_not_final = words("comma_not_before_final_after")
        self.clause = words("clause_starters")
        self.subordinators, self.sub_continues = phrases("subordinators"), words("subordinate_continues")
        self.markers, self.markers_plural = words("person_markers"), words("person_markers_plural")
        self.not_person, self.titles = words("not_person"), words("titles")
        self.titles_any, self.place_types = words("titles_before_any_name"), words("place_types")
        self.in_context = {word: frozenset(before) for word, before in cfg.get("names_in_context", {}).items()}

        names = list(cfg.get("proper_nouns", []))
        if cfg.get("builtin_proper_nouns", True):
            names += _read_names(_BUILTIN_NAMES)
        if cfg.get("proper_nouns_file"):
            names += _read_names(Path(models_dir or ".") / cfg["proper_nouns_file"])
        self._names = _Names(names)

    # ---- capital letters --------------------------------------------------
    def _capitals(self, text):
        text = " ".join(text.split())
        if self.fix_i:
            text = _PRONOUN_I.sub("I", text)
        text = self._capitalize_names(text)
        if self.capitalize:
            first = _LETTERS.search(text)
            if first and first.group().islower():  # not "iPhone"
                text = text[:first.start()] + text[first.start()].upper() + text[first.start() + 1:]
        return text

    def _capitalize_names(self, text):
        found = list(_LETTERS.finditer(text))
        low = [part.group().lower() for part in found]
        written = {}  # index of a word part -> how to write it
        i = 0
        while i < len(low):
            name = self._names.match(low, i)
            if name and all(text[found[j].end():found[j + 1].start()] in (" ", "-", "'", ". ")
                            for j in range(i, i + len(name) - 1)):
                written.update(zip(range(i, i + len(name)), name))
                i += len(name)
            else:
                i += 1

        def person(index):
            """Capitalise the word at index as a person; also the name after a title ("si kuya ben")."""
            if index < len(low) and low[index] not in self.not_person and len(low[index]) > 1:
                written.setdefault(index, low[index].capitalize())
                if low[index] in self.titles and index + 1 in written:
                    return index + 1
                return index
            return None

        for i, word in enumerate(low):
            following = i + 1
            if word in self.markers:
                person(following)
            elif word in self.markers_plural:
                last = person(following)
                while last is not None and last + 1 < len(low):  # "sina Ana Cruz at Ben"
                    if last + 1 in written:
                        last += 1
                    elif low[last + 1] == "at":
                        last = person(last + 2)
                    else:
                        break
            elif word in self.titles and (following in written or word in self.titles_any):
                if following in written or person(following) is not None:
                    written.setdefault(i, word.capitalize())
            elif i and word in self.place_types and i - 1 in written:
                written.setdefault(i, word.capitalize())
            elif i and low[i - 1] in self.in_context.get(word, ()):
                written.setdefault(i, word.capitalize())

        out, last = [], 0
        for i, part in enumerate(found):
            if i in written and part.group().islower():  # capitals that are already there are kept
                out += [text[last:part.start()], written[i]]
                last = part.end()
        return "".join(out) + text[last:]

    # ---- questions and exclamations ----------------------------------------
    @staticmethod
    def _starts_with(tokens, phrases):
        """The number of words of the phrase the sentence starts with, or 0."""
        return next((len(phrase) for phrase in phrases if tuple(tokens[:len(phrase)]) == phrase), 0)

    def _is_aux(self, word):
        return word in self.q_aux or word in self.q_neg

    def _tag(self, tokens):
        """Where a question tag at the end starts ("..., isn't it", "..., hindi ba"), or None."""
        tags = self.q_tags
        if self.skip_model.intersection(tokens[:-1]):
            tags = tags + self.q_tags_filipino
        for phrase in tags:
            start = len(tokens) - len(phrase)
            if start >= 1 and tuple(tokens[start:]) == phrase:
                return start
        start = len(tokens) - 2
        if start < 2 or tokens[-1] not in self.q_tag_subjects:
            return None
        before = tokens[start - 1]
        if before in self.q_tag_subjects or before in self.q_not_after or self._is_aux(before):
            return None  # "it wasn't you", "so do i", "you will have it"
        if tokens[start] in self.q_neg or tuple(tokens[start:]) in self.q_requests:
            return start
        negative = any(word in self.q_neg or word in ("not", "never", "no") for word in tokens[:start])
        return start if negative and tokens[start] in self.q_aux else None

    def _is_question(self, tokens):
        for i, word in enumerate(tokens):
            if word in self.q_particles:
                return not self.q_reported.intersection(tokens[1:i]) or tokens[0] in self.q_starters
        skipped = ""
        while len(tokens) > 1 and tokens[0] in self.q_skip:
            skipped, tokens = tokens[0], tokens[1:]
        first, second = tokens[0], (tokens[1] if len(tokens) > 1 else "")
        if first in self.q_starters:
            # "ano man" (whatever), "ilang taon nang ..." (for some years)
            return second != "man" and not (first in ("ilan", "ilang") and "nang" in tokens[1:4])
        if first in self.q_prepositions and second in self.q_starters:
            return tokens[2:3] != ["man"]
        if self._starts_with(tokens, self.q_phrases):
            return True
        if first in self.q_wh_prepositions and second in self.q_wh:
            return self._is_wh_question(second, tokens[1:])
        if _base(first) in self.q_wh:
            return first != _base(first) or self._is_wh_question(first, tokens)
        if self._is_aux(first) and skipped not in self.q_not_after:
            if first in self.q_aux_always:
                return second not in ("", "do", "be")  # "will do"
            if first in ("may", "shall"):
                return second in ("i", "we")
            return second in self.q_subjects or (first not in ("do", "have", "don't", "must")
                                                 and (second in self.q_determiners or self._is_name(second)))
        return False

    def _is_name(self, word):
        return bool(word) and self._names.match([word], 0) is not None

    def _is_wh_question(self, first, tokens):
        second = tokens[1] if len(tokens) > 1 else ""
        if not second:
            return True  # "why?"
        if self._is_aux(_base(second)) or second in self.q_neg or second in self.q_wh_follow:
            return True
        if second in self.q_subjects or _base(second) in self.q_subjects:
            return False  # "what i want is ...", "where he lives"
        if first in ("when", "where"):  # "where in manila do you live", but not "when the rain stops ..."
            return any(self._is_aux(word) and after in self.q_tag_subjects
                       for word, after in zip(tokens[2:5], tokens[3:6]))
        if first == "how":  # "how tall is he", but not "how tall he is"
            subject = next((i for i, word in enumerate(tokens) if i > 1 and _base(word) in self.q_subjects), 99)
            aux = next((i for i, word in enumerate(tokens) if i > 1 and self._is_aux(word)), 99)
            return aux < subject
        return second not in self.q_determiners

    def _is_strong_exclamation(self, tokens):
        """Patterns that would otherwise look like a question or a statement."""
        while len(tokens) > 1 and tokens[0] in ("oh", "naku", "wow", "grabe"):
            tokens = tokens[1:]
        if len(tokens) == 1:
            return tokens[0] in self.x_alone
        if self._starts_with(tokens, self.x_phrases):
            return True
        if tokens[0] in ("kay", "anong") and tokens[1] in self.x_qualities:
            return True
        return (tokens[0] == "how" and len(tokens) > 3 and not self._is_aux(tokens[1])
                and tokens[1] not in self.q_wh_follow and tokens[1] not in self.q_subjects
                and tokens[2] in self.q_subjects and self._is_aux(tokens[3]))  # "how lucky i am"

    # ---- commas -------------------------------------------------------------
    def _main_clause(self, tokens):
        """Where the main clause starts after "if ...", "when ..." and so on, or 0."""
        start = self._starts_with(tokens, self.subordinators)
        if not start:
            return 0
        for i in range(start + 2, len(tokens) - 1):
            word, before = tokens[i], tokens[i - 1]
            if before in self.sub_continues or before in self.q_determiners or before in self.q_neg:
                continue
            if word in ("i", "he", "she", "we", "they") or _base(word) != word and _base(word) in self.q_subjects:
                return i
            if word in ("you", "it", "there") and self._is_aux(tokens[i + 1]):
                return i
            if (word in self.q_aux_always or word in ("will", "should", "shall")) and before not in self.q_subjects:
                if word not in ("is", "am") and tokens[i + 1] in ("i", "you", "he", "she", "we", "they"):
                    return i  # "if it rains will you come"
            if word in self.q_wh and self._is_aux(tokens[i + 1]) and before not in self.q_subjects:
                return i  # "if he comes what should i say"
        return 0

    def _commas(self, tokens, tag, clause):
        """The words that get a comma in front of them."""
        places = {place for place in (tag, clause, self._opener(tokens)) if place}
        for i in range(2, len(tokens)):
            word, before = tokens[i], tokens[i - 1]
            if word in self.c_before and i + 1 < len(tokens):
                places.add(i)
            elif word in self.c_before_clause and i + 2 < len(tokens) and before not in self.c_not_after:
                if (tokens[i + 1] in self.clause or self._is_name(tokens[i + 1])
                        or self._is_aux(tokens[i + 1]) and tokens[i + 2] in self.q_tag_subjects):
                    places.add(i)
        if len(tokens) > 2 and tokens[-1] in self.c_final and tokens[-2] not in self.c_not_final:
            places.add(len(tokens) - 1)
        return places

    def _opener(self, tokens):
        """The word after an opening phrase that takes a comma ("Yes, ...", "Hi Tom, ..."), or 0."""
        end = self._starts_with(tokens, self.c_initial)
        if not end:
            called = len(tokens) > 3 and (tokens[0] in self.called or self._is_name(tokens[0]))
            return 1 if called and self._is_direct_question(tokens[1:]) else 0
        phrase = tuple(tokens[:end])
        while end < len(tokens) and tokens[end] in self.c_enclitics:
            end += 1
        if phrase in self.greetings and end < len(tokens):
            if tokens[end] in self.greeted or self._is_name(tokens[end]):
                end += 1
        if end >= len(tokens) or tokens[end] in self.c_not_before:
            return 0
        if phrase in self.c_only_clause and tokens[end] not in self.clause and not self._is_name(tokens[end]):
            return 0
        return end

    def _is_direct_question(self, tokens):
        """A question that can follow a name: "tom what were you doing", but not "tom is here"."""
        if tokens[0] in self.q_starters:
            return True
        aux = 1 if tokens[0] in self.q_wh else 0
        return self._is_aux(tokens[aux]) and len(tokens) > aux + 1 and tokens[aux + 1] in self.q_tag_subjects

    def _clauses(self, tokens, commas, main_clause):
        """The parts that can be a question: "Excuse me, could you help?", "Sorry po, pero sino ka?"."""
        if not main_clause:  # "when it rains, ..." is not a question by itself
            yield tokens
        for place in commas:
            if tokens[place] in self.c_before or tokens[place] in self.c_before_clause:
                place += 1
            if place < len(tokens):
                yield tokens[place:]

    # ---- public -------------------------------------------------------------
    def partial(self, text):
        """A sentence still being spoken: capitalised, with no ending mark yet."""
        return self._capitals(text) if self.enabled else text

    def sentence(self, text):
        """A finished sentence."""
        text = text.strip()
        if not text or not self.enabled:
            return text
        if self.model is not None and not self.skip_model.intersection(w.lower() for w in _WORD.findall(text)):
            text = self.model.add_punctuation_with_case(text).strip() or text
        text = self._capitals(text)
        found = list(_WORD.finditer(text))
        if not found:
            return text
        tokens = [word.group().lower().replace("’", "'") for word in found]
        tag, clause = self._tag(tokens), self._main_clause(tokens)
        commas = self._commas(tokens, tag, clause)
        for place in sorted(commas, reverse=True):
            end = found[place - 1].end()
            if text[end:found[place].start()] == " ":  # not where there is punctuation already
                text = text[:end] + "," + text[end:]
        if text[-1] in _END_MARKS:
            return text
        if self.exclaim and self._is_strong_exclamation(tokens):
            return text + self.exclaim
        if self.question and (tag or any(map(self._is_question, self._clauses(tokens, commas, clause)))):
            return text + self.question
        if self.exclaim and len(tokens) <= self.exclaim_max and tokens[0] in self.x_words:
            return text + self.exclaim
        return text + self.end
