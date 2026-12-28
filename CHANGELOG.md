# Changelog

## Unreleased

**Upgrading:** run `pip install -e .` again, because the dependencies changed. Not yet tested on a Raspberry Pi 5.

### Added

**Speech recognition**
* Two-pass recognition for live dictation, audio and video: each finished sentence is re-decoded by the non-streaming model in `caecus/models/asr/second_pass/`. Without that folder, only the streaming model is used.
* Language model (with LODR) for the beam search of both passes, read from `caecus/models/lang/` with the scales in `settings.json`. Without those files, beam search runs without it.
* Sentence rules for Filipino and English:
  * "?" for questions found by pattern (do/have/will/when/what's..., tag questions, Filipino question words and *ba*/*bang*), also after an opener, a name or an "if" clause.
  * "!" for exclamations like "What a beautiful day!" and "Naku!".
  * Commas before *pero*, *but* and similar words, after openers like "Yes,", after "if" and "when" clauses, and before tags like "isn't it".
  * Capital letters for names, places, months and days (`proper_nouns.txt`), and for any name after *si*, *ni*, *kay* or *sina*.
  * The word lists are in `caecus/services/punctuation_rules.py`.
* Optional English punctuation and casing model, off by default (see the README).
* Settings in `caecus/services/asr_settings.py`, overridden by the values tuned for the model in `caecus/models/settings.json`.
* `python -m caecus.services.engine <file>` prints a transcription and how long it took.

**Braille**
* Grade 2 (contracted) braille through liblouis: Unified English Braille and Filipino. Filipino needs liblouis 3.28 or newer; Raspberry Pi OS Bookworm packages 3.24 (see the README).
* **Auto / English / Filipino** choice on the Braille screen. Auto picks a language per paragraph by counting common words.

**File types**
* PowerPoint (`.ppt`, `.pptx`), Word 97-2003 (`.doc`), web pages (`.html`), WebP and HEIC images, M4A audio and WebM video. For these documents the preview shows the text that will be converted.
  * PowerPoint: text boxes, tables and grouped shapes, without speaker notes.
  * `.doc` and `.ppt` files are read directly, so Office or LibreOffice is not needed. Files from Office 95 or older must be saved again as `.docx` or `.pptx`.

**Reading aloud**
* When the text of a file opens, the app says "Transcription complete" and reads the text, offline. For dictated and typed text it says "Text ready" instead. **Stop reading** stops it, **Read aloud** reads the text as edited, and the **Read new text aloud** switch turns the automatic reading off.
* Filipino sentences use one voice; English, mixed sentences and numbers use another (`caecus/models/tts/`, see the README). Without the voices only these announcements are heard.

**App**
* `main.py` launcher in the project root.

### Changed

**Images and scanned PDFs**
* Text is read with RapidOCR (PP-OCRv6 models in `caecus/models/ocr/`) instead of Tesseract. It reads tilted, shadowed and coloured pages, *ñ*, and text under a signature far better, but takes longer per page. `caecus/services/ocr.py` can choose the faster `tiny` model.
* Progress is shown for each line read, and Cancel works in the middle of a page.
* Columns are read one after the other, tables row by row, and paragraphs are separated by a blank line.
* Tesseract is now the fallback when the models are missing. It also uses the Filipino and Spanish data when installed.
* `opencv-python` is replaced by `opencv-python-headless`. In an existing environment, run `pip uninstall opencv-python` before `pip install -e .`.

**Speech recognition**
* The app uses one speech model, loaded from `caecus/models/asr/`. `recommended_settings.json` is no longer read; its values are in `settings.json`.
* Speech is split into sentences at pauses. Each sentence gets a capital letter and an ending mark, and English "i" becomes "I".
* Both passes use beam search. The streaming pass is slower than with greedy search; `settings.json` can switch it back (see the README).

**Speed and memory**
* The two recognition passes run side by side with 2 threads each, to use the 4 cores of the Raspberry Pi 5. Live dictation no longer waits at the end of each sentence, and files finish sooner.
* The speech models load once, in the background and at the same time.
* A spoken recording is transcribed once instead of twice.
* Audio and video files are decoded by FFmpeg while they are transcribed, in 1 second steps (was 10). Long files need little memory, and progress and Cancel respond faster.
* Previews use less CPU: paused previews no longer redraw constantly, and video frames are resized on a single thread.
* Very large photos can no longer be zoomed until memory runs out.

**Documents**
* PDF text is read with PyMuPDF, which the preview already used.
* Scanned PDF pages are read as whole pages, at up to 2400 px (was 1200 px). Small print reads far better, but it takes longer.

**App**
* Speaking and typing share one box on the Import screen. Words appear as you speak, and a recording no longer opens the Preview screen.
* The microphone uses a larger buffer, to avoid dropped audio on slow devices.
* Braille line and page counts use the same wrapping as the embosser output.
* The `caecus` command starts the new GUI.

### Fixed

**Speech recognition**
* Perfectly silent gaps in audio and video files could add words that were not said ("and then"). Inaudible noise (`dither`) is now added before recognition.
* The end of the last word was cut off in audio and video transcripts.
* Pauses were never used as sentence ends, so a long recording was one unbroken stream.
* Live dictation boosted the end of a recording differently from the rest, which could change how the last seconds were heard.
* The recorder ignored `capture_latency` in `settings.json`.

**Files**
* Text in Word tables was shown in the preview but missing from the converted text.
* Text files saved as Windows-1252 lost accented letters ("café" became "caf"), and UTF-16 files were unreadable.
* Password-protected PDFs now give a clear message.
* Scanned PDFs are read even when Tesseract is not on the PATH, and a missing Tesseract is reported.
* The audio file picker lists `.wav` files.
* Saving as `.brf` writes ASCII braille instead of Unicode characters.

### Removed

* The old GUI (`caecus/gui/`, `caecus/main.py`) with its recorder and storage helpers.
* The librosa, moviepy, soundfile, pypdf and ffpyplayer dependencies.
* The WAV copy of each spoken recording in the temporary folder; nothing used it.
* Committed build output (`build/`, `caecus.egg-info/`).
