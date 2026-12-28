"""Speech-recognition settings: the defaults below, overridden by caecus/models/settings.json.
That file holds the values tuned for the installed model, so replacing the model needs no code change.
Only the keys you want to change need to be in settings.json. Unknown keys are ignored.
Paths (lm, lodr_fst, second_pass dir) are relative to caecus/models/."""
import json
from pathlib import Path

from caecus.config import MODELS_DIR
from caecus.services.punctuation_rules import RULES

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
    # Capital letters and punctuation of finished sentences: see punctuation_rules.py
    "punctuation": RULES,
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
