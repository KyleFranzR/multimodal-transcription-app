import time

import numpy as np
import pytest

from caecus.services import read_aloud
from caecus.services.read_aloud import ReadAloud, is_filipino, split_text


class FakePlayer:
    def __init__(self):
        self.written, self.finished, self.killed = [], False, False

    def write(self, samples):
        self.written.append(samples)

    def remaining(self):
        return 0.0

    def finish(self):
        self.finished = True

    def kill(self):
        self.killed = True

    close = kill


@pytest.fixture
def reader(monkeypatch):
    players = []

    def new_player():
        players.append(FakePlayer())
        return players[-1]

    reader = ReadAloud(new_player)
    reader.players, reader.spoken = players, []

    def speak(sentence, _stop):
        reader.spoken.append(sentence)
        time.sleep(0.02)
        return np.ones(100, dtype=np.float32)

    monkeypatch.setattr(reader, "_speak", speak)
    return reader


@pytest.mark.parametrize("sentence", ["Magandang umaga po sa inyong lahat.", "Pumunta si Charles sa palengke.",
                                      "Mag-aral ka nang mabuti.", "Hindî ko alám kung nasaán siya."])
def test_filipino_sentences(sentence):
    assert is_filipino(sentence)


@pytest.mark.parametrize("sentence", ["The meeting starts tomorrow.", "I am a man.", "May meeting kami bukas.",
                                      "Ang bayad ay 250 pesos."])
def test_english_mixed_and_numbers(sentence):
    assert not is_filipino(sentence)


def test_split_text():
    text = "Unang linya ng\ntalata ito. Okay ba?\n\n1. Si Dr. Cruz ay narito.\n\n...\n"
    parts = [part for part, _ in split_text(text)]
    assert parts == ["Unang linya ng talata ito.", "Okay ba?", "1. Si Dr. Cruz ay narito."]


def test_first_sentence_starts_soon():
    text = "Pagkatapos ng mahabang araw, umuwi ang mga tao sa kanilang bahay at nagpahinga nang mabuti. Isa pa."
    assert [part for part, _ in split_text(text)] == [
        "Pagkatapos ng mahabang araw,", "umuwi ang mga tao sa kanilang bahay at nagpahinga nang mabuti.", "Isa pa."]


def test_long_sentences_lose_nothing():
    for text in ("salita " * 200, "x" * 1000, "isa, dalawa, " * 80):
        parts = [part for part, _ in split_text(text)]
        assert all(len(part) <= read_aloud.LONGEST for part in parts)
        assert "".join(parts).replace(" ", "") == text.replace(" ", "")


@pytest.mark.parametrize("notice", [read_aloud.TRANSCRIPTION_COMPLETE, read_aloud.TEXT_READY])
def test_notice_then_text(reader, notice):
    reader.start("Una. Ikalawa.", notice)
    reader._thread.join(5)
    player = reader.players[0]
    assert reader.spoken == ["Una.", "Ikalawa."] and len(player.written) == 3
    first, lead = player.written[0], int(read_aloud.SETTINGS["lead_seconds"] * read_aloud.RATE)
    assert not first[:lead].any() and np.abs(first[lead:]).max() > 0.3
    assert player.finished and not reader.reading and not reader.error


def test_stop_and_start_again(reader):
    reader.start("Isa pa. " * 200)
    time.sleep(0.1)
    first = reader._thread
    reader.start("Bago.")
    first.join(5)
    reader._thread.join(5)
    assert reader.players[0].killed and not reader.players[0].finished
    assert "Bago." in reader.spoken
    assert len(reader.spoken) < 50 and reader.players[1].finished
    reader.close()


def test_no_speaker_is_not_a_crash():
    def broken():
        raise OSError("no speaker")

    reader = ReadAloud(broken)
    reader.start("Kumusta.")
    reader._thread.join(5)
    assert reader.error == "no speaker" and not reader.reading


def test_missing_voices_still_say_the_notice(monkeypatch, tmp_path):
    monkeypatch.setattr(read_aloud.config, "MODELS_DIR", tmp_path)
    player = FakePlayer()
    reader = ReadAloud(lambda: player)
    reader.start("Kumusta.", read_aloud.TEXT_READY)
    reader._thread.join(5)
    assert len(player.written) == 1 and "caecus/models/tts" in reader.error


@pytest.mark.parametrize("sentence", ["Magandang umaga po sa inyong lahat.", "The meeting starts tomorrow."])
def test_real_voices(sentence):
    if len(read_aloud.installed_voices()) < 2:
        pytest.skip("voices not installed")
    reader = ReadAloud()
    sound = reader._speak(sentence, reader._stop.__class__())
    assert 1 < len(sound) / read_aloud.RATE < 6 and 0.02 < float(np.sqrt(np.mean(sound ** 2))) < 0.2
    assert len(reader._voices) == 1  # only the voice that is needed is loaded
