"""Speech-recognition settings. Defaults live here; a model can override them with an `asr.json`
file placed in its own folder (caecus/models/main/asr.json), so replacing the model needs no code change.
Only the keys you want to change need to be in asr.json. Unknown keys are ignored.
Paths (hotwords_file, bpe_vocab, lm) are relative to the model folder."""
import json
from pathlib import Path

DEFAULTS = {
    # Recognizer
    "num_threads": 2,
    "feature_dim": 80,
    "decoding_method": "modified_beam_search",  # or "greedy_search" (slightly faster)
    "max_active_paths": 4,  # beam width; lower is faster
    "blank_penalty": 0.0,
    # Endpoints: a pause that ends a sentence. The text before it is finalised and punctuated.
    "enable_endpoint": True,
    "rule1_min_trailing_silence": 2.4,  # seconds of silence when nothing was recognised yet
    "rule2_min_trailing_silence": 1.2,  # seconds of silence after speech ends a sentence
    "rule3_min_utterance_length": 30.0,  # a sentence this long is cut even without a pause
    # Optional extras (empty = off). hotwords need modified_beam_search and a BPE model.
    "hotwords_file": "",
    "hotwords_score": 1.5,
    "modeling_unit": "",  # "bpe" when hotwords are used
    "bpe_vocab": "",
    "lm": "",  # external language model for shallow fusion
    "lm_scale": 0.1,
    # Audio feeding
    "feed_chunk_seconds": 0.2,  # audio given to the recognizer at a time (also the endpoint check rate)
    "tail_padding_seconds": 0.66,  # silence added at the end so the last word is not cut off
    "capture_latency": "high",  # microphone buffer: "high" avoids dropped audio on slow devices
    # Text finishing, applied to every finalised sentence
    "punctuation": {
        "enabled": True,
        "capitalize": True,  # first letter of the sentence
        "fix_pronoun_i": True,  # English "i", "i'm" -> "I", "I'm"
        "end_punctuation": ".",  # added only if the sentence has no ending mark; "" for none
        "question_punctuation": "?",
        # A sentence that starts with one of these, or has one of the "anywhere" words, ends with "?".
        "question_starters": [
            "ano", "anong", "sino", "sinong", "saan", "nasaan", "kailan", "bakit", "paano", "ilan",
            "magkano", "alin", "gaano", "kanino", "pwede", "puwede", "maaari",
            "what", "who", "whom", "whose", "where", "why", "how", "which",
            "is", "are", "was", "were", "does", "did", "can", "could", "would", "should",
        ],
        "question_anywhere": ["ba"],  # Filipino question particle
        "question_max_words": 16,  # longer sentences are usually statements, so no "?" is guessed
        # A comma is put in front of these words when they come after at least two other words.
        "comma_before": ["pero", "ngunit", "subalit", "datapwat", "samantala", "but", "although", "however"],
        # Names that are always capitalised (see proper_nouns.txt). Add more here or in a file.
        "builtin_proper_nouns": True,
        "proper_nouns": [],
        "proper_nouns_file": "",  # one word or phrase per line, relative to the model folder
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


def load(model_dir=None):
    """Defaults, overridden by the model folder's asr.json when it exists."""
    settings = {key: (dict(value) if isinstance(value, dict) else value) for key, value in DEFAULTS.items()}
    if model_dir is not None:
        path = Path(model_dir) / "asr.json"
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


def capture_latency(model_dir=None):
    """Microphone buffer setting for the recorder."""
    return load(model_dir).get("capture_latency", "high")
