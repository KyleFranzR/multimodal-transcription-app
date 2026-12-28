"""Speech-recognition settings: the defaults below, overridden by caecus/models/settings.json.
That file holds the values tuned for the installed model, so replacing the model needs no code change.
Only the keys you want to change need to be in settings.json. Unknown keys are ignored.
Paths (lm, lodr_fst, second_pass dir) are relative to caecus/models/."""
import json
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
MAIN_MODEL_DIR = MODELS_DIR / "asr"

DEFAULTS = {
    # Recognizer
    "num_threads": 2,  # the two passes run side by side: 2 + 2 threads = the 4 cores of the Raspberry Pi 5
    "feature_dim": 80,
    "decoding_method": "modified_beam_search",  # or "greedy_search" (faster, but without the language model)
    "max_active_paths": 4,  # beam width; lower is faster
    "blank_penalty": 0.5,  # streaming pass
    # Endpoints: a pause that ends a sentence. The text before it is finalised and punctuated.
    "enable_endpoint": True,
    "rule1_min_trailing_silence": 2.4,  # seconds of silence when nothing was recognised yet
    "rule2_min_trailing_silence": 1.2,  # seconds of silence after speech ends a sentence
    "rule3_min_utterance_length": 30.0,  # a sentence this long is cut even without a pause
    # Two-pass recognition: the streaming model shows live text, and at each endpoint the finished segment
    # is re-decoded by the non-streaming model in `dir` (it sees the whole segment, so it is more accurate).
    # If the folder is missing, only the streaming pass is used.
    "second_pass": {
        "enabled": True,
        "dir": "asr/second_pass",
        "num_threads": 2,
        "decoding_method": "modified_beam_search",  # or "greedy_search" (faster)
        "max_active_paths": 4,
        "blank_penalty": 0.0,
        "lm": "",  # same meaning as below, but this pass needs the "no-state" export of the language model
        "lm_scale": 0.5,
        "lodr_fst": "",
        "lodr_scale": 0.0,
    },
    # Language model for the streaming pass ("" = off; beam search only). The files are in
    # caecus/models/lang/, so settings.json names them as "lang/<file>".
    "lm": "",
    "lm_scale": 0.35,
    "lm_shallow_fusion": True,  # True: guides every step of the search; False: only re-ranks the results
    "lodr_fst": "",  # 2-gram that offsets what the speech model already learned about word order
    "lodr_scale": 0.0,  # negative
    # Audio feeding
    "feed_chunk_seconds": 0.2,  # audio given to the recognizer at a time (also the endpoint check rate)
    "tail_padding_seconds": 0.66,  # silence added at the end so the last word is not cut off
    "dither": 0.0001,  # inaudible noise that stops invented words in perfectly silent audio; 0 = off
    "capture_latency": "high",  # microphone buffer: "high" avoids dropped audio on slow devices
    # Text finishing, applied to every finalised sentence
    "punctuation": {
        "enabled": True,
        "capitalize": True,  # first letter of the sentence
        "fix_pronoun_i": True,  # English "i", "i'm" -> "I", "I'm"
        "end_punctuation": ".",  # added only if the sentence has no ending mark; "" for none
        "question_punctuation": "?",
        # ---- Questions. A finished sentence gets "?" when one of these patterns matches. ----
        "question_max_words": 16,  # start-of-sentence patterns only apply up to this length
        "question_skip_leading": ["so", "and", "but", "then", "well", "okay", "ok", "now", "um", "uh", "oh",
                                  "hey", "hi", "hello", "yes", "no", "sorry", "please", "also", "anyway", "tapos", "at", "eh", "sige",
                                  "teka", "hoy", "pero", "kaya"],  # ignored when looking at how it starts
        # Filipino: a sentence starting with one of these is a question.
        "question_starters": ["ano", "anong", "sino", "sinong", "saan", "nasaan", "kailan", "bakit", "paano",
                              "ilan", "ilang", "magkano", "alin", "aling", "gaano", "kanino", "kumusta",
                              "kamusta", "pwede", "puwede", "maaari", "papaano", "nasaan", "ilang"],
        "question_anywhere": ["ba", "bang", "diba"],  # Filipino question particles, anywhere in the sentence
        # English
        "question_wh": ["what", "which", "who", "whom", "whose", "where", "when", "why", "how"],
        "question_wh_open": ["who", "whom", "whose", "which", "why"],  # question even without an auxiliary
        "question_wh_follow": ["much", "many", "long", "old", "far", "often", "about", "else", "time", "kind",
                               "come", "if", "for", "not"],  # "how much", "what time", "why not"
        "question_aux": ["is", "are", "was", "were", "am", "do", "does", "did", "have", "has", "had", "can",
                         "could", "will", "would", "shall", "should", "may", "might", "must"],
        "question_aux_noun": ["is", "are", "was", "were", "does", "did", "has", "had", "can", "could", "will",
                              "would", "should", "may", "might"],  # may also be followed by "the", "my", ...
        "question_negative_aux": ["isn't", "aren't", "wasn't", "weren't", "don't", "doesn't", "didn't",
                                  "won't", "wouldn't", "can't", "couldn't", "shouldn't", "haven't", "hasn't",
                                  "hadn't"],
        "question_subjects": ["i", "you", "he", "she", "it", "we", "they", "there", "this", "that", "these",
                              "those", "anyone", "anybody", "everyone", "everybody", "someone", "somebody",
                              "anything", "everything", "nobody"],
        "question_determiners": ["the", "a", "an", "my", "your", "his", "her", "our", "their"],
        # ---- Exclamations: a short sentence that starts with one of these ends with "!" ----
        "exclamation_words": ["wow", "ouch", "yay", "hooray", "hurray", "congratulations", "bravo", "naku",
                              "aray", "grabe", "ayan", "yehey"],
        "exclamation_max_words": 6,
        "exclamation_punctuation": "!",
        # ---- Commas ----
        # In front of these words, when they come after at least two other words.
        "comma_before": ["pero", "ngunit", "subalit", "datapwat", "samantala", "but", "although", "however"],
        # After these at the start of a sentence, when more words follow ("Yes, I know.").
        "comma_after_initial": [
            "yes", "okay", "ok", "well", "oh", "hello", "hi", "hey", "however", "therefore", "meanwhile",
            "anyway", "actually", "honestly", "basically", "unfortunately", "fortunately", "finally",
            "of course", "for example", "in fact", "by the way", "on the other hand", "good morning",
            "good afternoon", "good evening", "good night", "wow", "sorry",
            "oo", "opo", "sige", "uy", "hoy", "naku", "aba", "salamat", "pasensya", "halimbawa",
            "samakatuwid", "gayunpaman", "sa katunayan", "sa totoo lang", "magandang umaga",
            "magandang hapon", "magandang gabi", "magandang tanghali",
        ],
        # Names that are always capitalised (see proper_nouns.txt). Add more here or in a file.
        "builtin_proper_nouns": True,
        "proper_nouns": [],
        "proper_nouns_file": "",  # one word or phrase per line, relative to caecus/models/
        # Optional English punctuation and casing model (sherpa-onnx online punctuation: commas,
        # question marks, names). A folder with model.int8.onnx and bpe.vocab, relative to caecus/models/
        # or absolute. "" = off. It is English only, so a sentence with any word below is left to the
        # simple rules above.
        "model_dir": "",
        "model_num_threads": 1,
        "skip_model_if_words": [
            "ang", "ng", "mga", "sa", "ay", "si", "ni", "nina", "sina", "kay", "ko", "mo", "niya", "namin",
            "natin", "ninyo", "nila", "ako", "ikaw", "siya", "kami", "tayo", "kayo", "sila", "ito", "iyan",
            "iyon", "dito", "diyan", "doon", "hindi", "po", "opo", "naman", "kung", "kapag", "dahil", "pero",
            "ngunit", "para", "wala", "mayroon", "meron", "ano", "sino", "saan", "kailan", "bakit", "paano",
            "daw", "raw", "yung", "yan", "ba", "na", "pa", "ka",
        ],
    },
}


def load(models_dir=MODELS_DIR):
    """Defaults, then settings.json in the models folder."""
    settings = {key: (dict(value) if isinstance(value, dict) else value) for key, value in DEFAULTS.items()}
    path = Path(models_dir) / "settings.json"
    if path.is_file():
        try:
            override = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"Cannot read {path}: {exc}") from exc
        if isinstance(override, dict):
            for key, value in override.items():
                if key not in settings:
                    continue
                if isinstance(settings[key], dict) and isinstance(value, dict):
                    settings[key].update({k: v for k, v in value.items() if k in settings[key]})
                else:
                    settings[key] = value
    return settings


def capture_latency(models_dir=MODELS_DIR):
    """Microphone buffer setting for the recorder."""
    try:
        return load(models_dir)["capture_latency"]
    except ValueError:  # a broken settings.json is reported by the speech engine; recording still works
        return DEFAULTS["capture_latency"]
