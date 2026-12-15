# Changelog

## Unreleased

### Added
* Grade 2 (contracted) braille through liblouis: Unified English Braille and Filipino.
* **Auto / English / Filipino** choice on the Braille screen. Auto picks a language per paragraph by counting common words.
* `main.py` launcher in the project root.
* Empty `caecus/models/main/` folder for the speech model.

### Changed
* Speaking and typing share one box on the Import screen. Words appear as you speak, and a recording no longer opens the Preview screen.
* The `caecus` command now starts the new GUI.
* The speech model is loaded from `caecus/models/main/`.
* Braille line and page counts use the same wrapping as the embosser output.
* Scanned PDF pages are shrunk to at most 2400 px before OCR (was 1200 px), which reads small print far better but takes longer.
* Less work on the Raspberry Pi: the speech model loads once in the background, a spoken recording is transcribed once instead of twice, paused previews no longer redraw constantly, video preview resizes on a single thread, and very large photos can no longer be zoomed until memory runs out.

### Fixed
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
