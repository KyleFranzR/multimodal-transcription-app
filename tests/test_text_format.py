"""Punctuation and capitalisation of finished sentences (English and Filipino)."""
import time

import pytest

from caecus.services import asr_settings
from caecus.services.punctuation_rules import RULES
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
    ("it is nice isn't it", "It is nice, isn't it?"),
    ("so what do you think", "So what do you think?"),
    ("hello how are you", "Hello, how are you?"),
    ("is the car ready", "Is the car ready?"),
    ("may i come in", "May I come in?"),
    # English statements stay statements
    ("what i want is peace", "What I want is peace."),
    ("when i was young i played outside", "When I was young, I played outside."),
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
    # Questions after an opener, a clause or a name
    ("excuse me could you help me", "Excuse me, could you help me?"),
    ("if it rains will you stay", "If it rains, will you stay?"),
    ("tom what are you doing", "Tom, what are you doing?"),
    ("paumanhin po pero sino po kayo", "Paumanhin po, pero sino po kayo?"),
    ("ma bakit wala siya", "Ma, bakit wala siya?"),
    ("is dinner ready", "Is dinner ready?"),
    ("where in manila do you live", "Where in Manila do you live?"),
    ("to what degree are you interested", "To what degree are you interested?"),
    ("masarap hindi po ba", "Masarap, hindi po ba?"),
    ("hindi ito mura no", "Hindi ito mura, no?"),
    ("he isn't coming is he", "He isn't coming, is he?"),
    ("pass me the salt would you", "Pass me the salt, would you?"),
    ("sa anong oras ang klase", "Sa anong oras ang klase?"),
    ("gusto mo ng kape", "Gusto mo ng kape?"),
    # These look like questions
    ("hindi ko alam kung pupunta ba siya", "Hindi ko alam kung pupunta ba siya."),
    ("puwede kong dalhin iyan", "Puwede kong dalhin iyan."),
    ("ilang taon nang sira ang bahay", "Ilang taon nang sira ang bahay."),
    ("i can't ask him to do that", "I can't ask him to do that."),
    ("i know who you are", "I know who you are."),
    ("it wasn't you", "It wasn't you."),
    ("tom was there all morning", "Tom was there all morning."),
    # Commas that depend on the next word
    ("salamat sa tulong ninyo", "Salamat sa tulong ninyo."),
    ("sa totoo lang po ayaw ko", "Sa totoo lang po, ayaw ko."),
    ("magandang umaga po sa inyong lahat", "Magandang umaga po sa inyong lahat."),
    ("hi everyone welcome back", "Hi everyone, welcome back."),
    ("sorry for the delay", "Sorry for the delay."),
    ("there is nothing but trouble", "There is nothing but trouble."),
    ("however hard it is we will try", "However hard it is we will try."),
    ("come here please", "Come here, please."),
    ("he is hard to please", "He is hard to please."),
    # Exclamations
    ("what a beautiful day", "What a beautiful day!"),
    ("how lucky i am", "How lucky I am!"),
    ("maligayang kaarawan sa iyo", "Maligayang kaarawan sa iyo!"),
    ("kay ganda ng umaga", "Kay ganda ng umaga!"),
    ("tulong", "Tulong!"),
    # Names: from the list, with endings, and people who are in no list
    ("the man who came is from the us", "The man who came is from the US."),
    ("sumakay kami ng mrt at lrt", "Sumakay kami ng MRT at LRT."),
    ("that is tom's iphone", "That is Tom's iPhone."),
    ("iphone ang gamit ko", "iPhone ang gamit ko."),
    ("marunong siyang mag-ingles", "Marunong siyang mag-Ingles."),
    ("pilipinong guro ang kausap ko", "Pilipinong guro ang kausap ko."),
    ("kausap ni liway si bayani", "Kausap ni Liway si Bayani."),
    ("pumunta sina isko at tala sa palengke", "Pumunta sina Isko at Tala sa palengke."),
    ("nakita ko si kuya ben", "Nakita ko si Kuya Ben."),
    ("nagtuturo si mister abad", "Nagtuturo si Mister Abad."),
    ("she studies at harvard university", "She studies at Harvard University."),
    # Common words that are also names
    ("ni hindi siya tumawag", "Ni hindi siya tumawag."),
    ("aalis kami sa susunod na linggo", "Aalis kami sa susunod na linggo."),
    ("nagsisimba kami tuwing linggo", "Nagsisimba kami tuwing Linggo."),
    ("magandang hapon po", "Magandang hapon po."),
    ("ang pag-ibig ay nasa puso", "Ang pag-ibig ay nasa puso."),
    ("we may go in may", "We may go in May."),
    # Already finished text is left alone
    ("Already Fine.", "Already Fine."),
    ("Is this right?", "Is this right?"),
    ("", ""),
]


@pytest.mark.parametrize("raw, expected", CASES)
def test_sentence(fmt, raw, expected):
    assert fmt.sentence(raw) == expected


def test_names_can_be_added():
    rules = {**asr_settings.DEFAULTS["punctuation"], "proper_nouns": ["barangay malinis", "eTranscribe"]}
    assert TextFormatter(rules).sentence("gamit sa barangay malinis ang etranscribe") == (
        "Gamit sa Barangay Malinis ang eTranscribe.")


def test_rules_are_well_formed():
    for key, value in RULES.items():
        if isinstance(value, list):
            assert all(word and word == word.lower().strip() and "," not in word for word in value), key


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
