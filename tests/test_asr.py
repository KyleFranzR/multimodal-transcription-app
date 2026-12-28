"""Speech recognition: settings, and no invented words in silence. Model tests are skipped if it is not installed."""
import json

import numpy as np
import pytest

from caecus import config
from caecus.processors.audio import AudioProcessor, probe, read_audio
from caecus.services import asr_settings

SAMPLE = "storage/samples/speech.wav"


def test_capture_latency_reads_settings_json(tmp_path):
    assert asr_settings.capture_latency(tmp_path) == "high"
    (tmp_path / "settings.json").write_text(json.dumps({"capture_latency": "low"}), encoding="utf-8")
    assert asr_settings.capture_latency(tmp_path) == "low"


def test_capture_latency_survives_broken_settings_json(tmp_path):
    (tmp_path / "settings.json").write_text("{", encoding="utf-8")
    assert asr_settings.capture_latency(tmp_path) == "high"


def test_settings_json_overrides_only_its_own_keys(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"blank_penalty": 0.7, "second_pass": {"lm_scale": 0.2}}),
                                       encoding="utf-8")
    settings, defaults = asr_settings.load(tmp_path), asr_settings.DEFAULTS
    assert settings["blank_penalty"] == 0.7 and settings["second_pass"]["lm_scale"] == 0.2
    assert settings["second_pass"]["num_threads"] == defaults["second_pass"]["num_threads"]
    assert defaults["second_pass"]["lm_scale"] != 0.2  # the defaults are not changed


def test_project_settings_json_uses_beam_search_and_language_model():
    raw = json.loads((config.MODELS_DIR / "settings.json").read_text(encoding="utf-8"))
    settings = asr_settings.load()
    for given, used in ((raw, settings), (raw["second_pass"], settings["second_pass"])):
        assert set(given) <= set(used)  # a misspelled key would be ignored
        assert used["decoding_method"] == "modified_beam_search" and used["lm"] and used["lodr_fst"]


def test_language_model_options(tmp_path):
    from caecus.services.engine import ASRService
    service = ASRService.__new__(ASRService)  # without loading a model
    service.models_dir = tmp_path
    cfg = {"lm": "a.onnx", "lm_scale": 0.3, "lodr_fst": "c.fst", "lodr_scale": -0.1}
    (tmp_path / "a.onnx").touch()
    assert service._lm_options(cfg, "modified_beam_search") == {}  # one file is missing
    (tmp_path / "c.fst").touch()
    assert service._lm_options(cfg, "greedy_search") == {}
    assert service._lm_options(cfg, "modified_beam_search") == {
        "lm": str(tmp_path / "a.onnx"), "lm_scale": 0.3, "lodr_fst": str(tmp_path / "c.fst"), "lodr_scale": -0.1}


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


def test_cancel_drops_waiting_second_passes(asr):
    if asr.second_pass is None:
        pytest.skip("second pass not installed")
    speech = np.concatenate(list(read_audio(SAMPLE)))
    session = asr.new_session()
    session.feed(np.concatenate([speech, np.zeros(32000, dtype=np.float32)] * 2))
    session.cancel()
    assert session.text == ""
    session = asr.new_session()
    session.feed(speech)
    assert "yellow lamps" in session.finish()


def test_files_without_sound(tmp_path):
    assert probe("storage/samples/silent.mp4")[0] is False
    broken = tmp_path / "broken.mp3"
    broken.write_bytes(b"not audio")
    with pytest.raises(RuntimeError):
        probe(broken)
