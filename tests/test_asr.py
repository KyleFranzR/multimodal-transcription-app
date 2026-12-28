"""Speech recognition: settings, and no invented words in silence. Model tests are skipped if it is not installed."""
import json

import numpy as np
import pytest
import soundfile as sf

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
    speech, rate = sf.read(SAMPLE, dtype="float32")
    assert rate == 16000

    def transcribe(samples):
        session = asr.new_session()
        if not two_pass:
            session._second = None
        session.feed(samples)
        return session.finish()

    expected = transcribe(speech)
    assert expected
    assert transcribe(np.concatenate([speech, np.zeros(3 * rate, dtype=np.float32)])) == expected
