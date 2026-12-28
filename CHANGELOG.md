# Changelog

## Unreleased

### Added
* Grade 2 (contracted) braille through liblouis: Unified English Braille and Filipino.
* **Auto / English / Filipino** choice on the Braille screen. Auto picks a language per paragraph by counting common words.
* `main.py` launcher in the project root.
* Empty `caecus/models/main/` folder for the speech model.
* Filipino and English sentence rules: "?" for questions found by pattern (do/have/will/when/what's..., tag questions, Filipino question words and *ba*/*bang*), "!" for short exclamations, commas before *pero*, *but* and similar words and after openers like "Yes,", and capital letters for names, places, months and days (`proper_nouns.txt`).
* Optional English punctuation and casing model (commas, question marks, names), off by default. See the README.

* Two-pass recognition: each finished sentence is re-decoded by the non-streaming model in `caecus/models/main/second_pass/`, for live dictation, audio and video. Falls back to streaming only if the folder is missing.
* The model's `recommended_settings.json` is read automatically (streaming blank penalty 0.5, tail padding 0.66 s, second-pass blank penalty 0.0).

### Changed
* Speech recognition uses 4 threads (was 2), to use all cores of the Raspberry Pi 5.
* Speech is split into sentences at pauses. Each sentence gets a capital letter and an ending mark (and English "i" becomes "I"), for live dictation and for audio and video files.
* Speech recognition uses greedy search (`greedy_search`; beam search gave no real gain for the model) and waits 0.66 s of silence at the end so the last word is not cut off.
* Recognizer, endpoint and punctuation settings are in `caecus/services/asr_settings.py` and can be overridden per model with an `asr.json` next to the model files.
* Files are transcribed in 1 second steps (was 10), so progress and Cancel respond faster.
* The microphone uses a larger buffer to avoid dropped audio on slow devices.
* Speaking and typing share one box on the Import screen. Words appear as you speak, and a recording no longer opens the Preview screen.
* The `caecus` command now starts the new GUI.
* The speech model is loaded from `caecus/models/main/`.
* Braille line and page counts use the same wrapping as the embosser output.
* Scanned PDF pages are shrunk to at most 2400 px before OCR (was 1200 px), which reads small print far better but takes longer.
* Less work on the Raspberry Pi: the speech model loads once in the background, a spoken recording is transcribed once instead of twice, paused previews no longer redraw constantly, video preview resizes on a single thread, and very large photos can no longer be zoomed until memory runs out.

### Fixed
* Perfectly silent gaps in audio and video files could add words that were not said ("and then"). Inaudible noise (`dither`) is now added before recognition.
* `capture_latency` in the model's `asr.json` was ignored by the recorder.
* Live dictation boosted the end of a recording differently from the rest, which could change how the last seconds were heard.
* Pauses were never used as sentence ends, so a long recording was one unbroken stream.
* Audio and video transcripts no longer lose the end of the last word.
* The audio file picker now lists `.wav` files.
* Scanned PDFs are read even when Tesseract is not on the PATH, and a missing Tesseract is now reported.
* Saving as `.brf` writes ASCII braille instead of Unicode characters.

### Removed
* The old GUI (`caecus/gui/`, `caecus/main.py`) with its recorder and storage helpers.
* Committed build output (`build/`, `caecus.egg-info/`).
* The unused `ffpyplayer` dependency.

### Setup notes
* Braille output needs liblouis (see the README). Filipino needs version 3.28 or newer, and Raspberry Pi OS Bookworm packages 3.24.
* Not yet tested on a Raspberry Pi 5.
