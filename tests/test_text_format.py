"""Punctuation and capitalisation of finished sentences (English and Filipino)."""
import time

import pytest

from caecus.services import asr_settings
from caecus.services.text_format import TextFormatter


@pytest.fixture(scope="module")
def fmt():
    return TextFormatter(asr_settings.DEFAULTS["punctuation"])


CASES = [
    # English questions
    ("do you like pizza", "Do you like pizza?"),
    ("have you seen my keys", "Have you seen my keys?"),
    ("will you come with us", "Will you come with us?"),
    ("when did you arrive", "When did you arrive?"),
    ("what time is it", "What time is it?"),
    ("how much is this", "How much is this?"),
    ("what color is your car", "What color is your car?"),
    ("where's the bathroom", "Where's the bathroom?"),
    ("what's your name", "What's your name?"),
    ("isn't it nice", "Isn't it nice?"),
    ("it is nice isn't it", "It is nice isn't it?"),
    ("so what do you think", "So what do you think?"),
    ("hello how are you", "Hello, how are you?"),
    ("is the car ready", "Is the car ready?"),
    ("may i come in", "May I come in?"),
    # English statements stay statements
    ("what i want is peace", "What I want is peace."),
    ("when i was young i played outside", "When I was young I played outside."),
    ("where i come from it is cold", "Where I come from it is cold."),
    ("do the dishes", "Do the dishes."),
    ("do not go", "Do not go."),
    ("have a seat", "Have a seat."),
    ("how nice", "How nice."),
    ("the dog is big", "The dog is big."),
    ("i think i'm done", "I think I'm done."),
    # English commas, names, exclamations
    ("yes i know", "Yes, I know."),
    ("however it rained", "However, it rained."),
    ("of course i will go to manila", "Of course, I will go to Manila."),
    ("i went to new york in january but it was cold", "I went to New York in January, but it was cold."),
    ("wow that is great", "Wow, that is great!"),
    # Filipino questions
    ("ano ang pangalan mo", "Ano ang pangalan mo?"),
    ("kumusta ka na", "Kumusta ka na?"),
    ("gusto mo ba ng kape", "Gusto mo ba ng kape?"),
    ("mayroon ka bang pera", "Mayroon ka bang pera?"),
    ("saan ka pupunta", "Saan ka pupunta?"),
    ("ilang taon ka na", "Ilang taon ka na?"),
    ("diba sabi mo", "Diba sabi mo?"),
    ("sino ang kasama mo", "Sino ang kasama mo?"),
    ("pwede ba akong umupo", "Pwede ba akong umupo?"),
    # Filipino statements, commas, names
    ("kumain na ako", "Kumain na ako."),
    ("pumunta ako sa palengke", "Pumunta ako sa palengke."),
    ("may problema sa bahay", "May problema sa bahay."),
    ("gusto kong pumunta sa maynila pero umuulan sa quezon city",
     "Gusto kong pumunta sa Maynila, pero umuulan sa Quezon City."),
    ("si juan dela cruz ay nasa cebu", "Si Juan Dela Cruz ay nasa Cebu."),
    ("sa totoo lang hindi ko alam", "Sa totoo lang, hindi ko alam."),
    ("oo alam ko", "Oo, alam ko."),
    ("naku", "Naku!"),
    ("pero hindi", "Pero hindi."),
    # Mixed (Taglish)
    ("i think we should go sa mall bukas", "I think we should go sa mall bukas."),
    ("ano yung meeting tomorrow", "Ano yung meeting tomorrow?"),
    # Already finished text is left alone
    ("Already Fine.", "Already Fine."),
    ("Is this right?", "Is this right?"),
    ("", ""),
]


@pytest.mark.parametrize("raw, expected", CASES)
def test_sentence(fmt, raw, expected):
    assert fmt.sentence(raw) == expected


def test_partial_has_no_ending_mark(fmt):
    assert fmt.partial("si juan ay nasa maynila") == "Si Juan ay nasa Maynila"


def test_disabled_changes_nothing():
    cfg = {**asr_settings.DEFAULTS["punctuation"], "enabled": False}
    assert TextFormatter(cfg).sentence("do you like pizza") == "do you like pizza"


def test_is_fast(fmt):
    start = time.perf_counter()
    for _ in range(200):
        for raw, _expected in CASES:
            fmt.sentence(raw)
    per_sentence = (time.perf_counter() - start) / (200 * len(CASES))
    assert per_sentence < 0.001  # well under 1 ms
