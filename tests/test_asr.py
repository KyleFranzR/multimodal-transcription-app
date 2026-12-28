"""Speech recognition: settings, and no invented words in silence. Model tests are skipped if it is not installed."""
import json

import numpy as np
import pytest

from caecus.processors.audio import AudioProcessor, probe, read_audio
from caecus.services import asr_settings

SAMPLE = "storage/samples/speech.wav"


def test_capture_latency_reads_asr_json(tmp_path):
    assert asr_settings.capture_latency(tmp_path) == "high"
    (tmp_path / "asr.json").write_text(json.dumps({"capture_latency": "low"}), encoding="utf-8")
    assert asr_settings.capture_latency(tmp_path) == "low"


def test_capture_latency_survives_broken_asr_json(tmp_path):
    (tmp_path / "asr.json").write_text("{", encoding="utf-8")
    assert asr_settings.capture_latency(tmp_path) == "high"


@pytest.fixture(scope="module")
def asr():
    if not (asr_settings.MAIN_MODEL_DIR / "tokens.txt").is_file():
        pytest.skip("speech model not installed")
    from caecus.services.engine import ASRService
    return ASRService()


@pytest.mark.parametrize("two_pass", [True, False])
def test_silence_adds_no_words(asr, two_pass):
    if two_pass and asr.second_pass is None:
        pytest.skip("second pass not installed")
    speech, rate = np.concatenate(list(read_audio(SAMPLE))), 16000

    def transcribe(samples):
        session = asr.new_session()
        if not two_pass:
            session._second = None
        session.feed(samples)
        return session.finish()

    expected = transcribe(speech)
    assert expected
    assert transcribe(np.concatenate([speech, np.zeros(3 * rate, dtype=np.float32)])) == expected


def test_sentences_stay_in_order(asr):
    speech = np.concatenate(list(read_audio(SAMPLE)))
    pause = np.zeros(32000, dtype=np.float32)
    session = asr.new_session()
    session.feed(speech)
    single = session.finish()
    session = asr.new_session()
    session.feed(np.concatenate([speech, pause, speech[:len(speech) // 2], pause, speech]))
    text = session.finish()
    assert text.startswith(single) and text.endswith(single) and text.count(".") == 3


@pytest.mark.parametrize("name", ["speech.mp3", "speech.m4a", "speech.ogg", "video.mp4", "video.mov", "video.webm"])
def test_formats(asr, name):
    progress = []
    text = AudioProcessor(asr).process(f"storage/samples/{name}", progress.append)
    assert "yellow lamps" in text and progress[-1] == pytest.approx(1.0, abs=0.05)


def test_cancel_stops_early(asr):
    progress = []
    assert AudioProcessor(asr).process(SAMPLE, progress.append, lambda: len(progress) >= 2) == ""
    assert len(progress) == 2


def test_files_without_sound(tmp_path):
    assert probe("storage/samples/silent.mp4")[0] is False
    broken = tmp_path / "broken.mp3"
    broken.write_bytes(b"not audio")
    with pytest.raises(RuntimeError):
        probe(broken)
