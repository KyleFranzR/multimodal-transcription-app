# multimodal-transcription-app
Transcribes spoken speech and files such as documents, image, video, and audio.

---

## Features

* **Speech Transcription:** Record from a microphone and transcribe via `sherpa-onnx`.
* **Multimodal File Processing:** Supports documents (`.pdf`, `.doc`, `.docx`, `.ppt`, `.pptx`, `.txt`, `.html`), images (`.jpg`, `.png`, `.webp`, `.heic`, `.bmp`, read with RapidOCR), audio files (`.mp3`, `.wav`, `.m4a`, `.ogg`), and video files (`.mp4`, `.mov`, `.webm`).
* **Grade 2 Braille:** Converts the text to contracted English or Filipino braille.
* **Fully Offline & Edge-Native:** Designed for local inference with zero cloud dependency.

---

## System Requirements

* **Hardware:** Raspberry Pi 5 (or x86_64 Windows/Linux host for development).
* **OS:** Raspberry Pi OS 64-bit (Bookworm or newer) or Linux / Windows.
* **Python:** `>= 3.10`

---

## External Binaries & Models Setup

Because large binaries and models are excluded from version control, you must place them inside the project directories before running the app.

When you are done, the folders should look like this:

```text
caecus/
├── bin/
│   ├── Tesseract-OCR/              # optional fallback; Windows only if not installed system-wide
│   │   ├── tesseract.exe
│   │   └── tessdata/
│   └── liblouis/                   # Windows, or built from source on Bookworm
│       ├── bin/liblouis.dll        # Windows
│       ├── lib/liblouis.so         # Linux / Raspberry Pi
│       └── share/liblouis/tables/
└── models/
    ├── settings.json               # settings tuned for the model (in the repository)
    ├── asr/
    │   ├── encoder.int8.onnx       # file names can differ, but must contain
    │   ├── decoder.onnx            # "encoder", "decoder" or "joiner"
    │   ├── joiner.int8.onnx
    │   ├── tokens.txt
    │   └── second_pass/            # optional: non-streaming export for two-pass recognition
    │       ├── encoder.int8.onnx
    │       ├── decoder.onnx
    │       ├── joiner.int8.onnx
    │       └── tokens.txt
    ├── lang/                       # optional: language model for the beam search
    │   ├── with-state.int8.onnx
    │   ├── no-state.int8.onnx
    │   └── lodr_2gram.fst
    ├── tts/                        # optional: voices for reading aloud
    │   ├── filipino/               # model.onnx, tokens.txt
    │   └── english/                # the files of the Supertonic 3 archive
    └── ocr/                        # reads text in images and scanned PDFs
        ├── PP-OCRv6_det_small.onnx
        ├── PP-OCRv6_rec_small.onnx
        ├── PP-OCRv6_det_tiny.onnx  # the two tiny files are only needed for "model": "tiny"
        ├── PP-OCRv6_rec_tiny.onnx
        └── ch_ppocr_mobile_v2.0_cls_mobile.onnx
```

On Raspberry Pi OS, Tesseract (and liblouis on Trixie or newer) comes from `apt`, so `bin/` can stay empty for those.

### 1. OCR (text in images and scanned PDFs)

Images are read with [RapidOCR](https://github.com/RapidAI/RapidOCR), which runs the PP-OCR models offline. Download these files into `caecus/models/ocr/`:

* [PP-OCRv6_det_small.onnx](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/det/PP-OCRv6_det_small.onnx) and [PP-OCRv6_rec_small.onnx](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/rec/PP-OCRv6_rec_small.onnx)
* [PP-OCRv6_det_tiny.onnx](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/det/PP-OCRv6_det_tiny.onnx) and [PP-OCRv6_rec_tiny.onnx](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/rec/PP-OCRv6_rec_tiny.onnx) (optional)
* [ch_ppocr_mobile_v2.0_cls_mobile.onnx](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_mobile.onnx)

`SETTINGS` at the top of `caecus/services/ocr.py` chooses the model: `"small"` is the most accurate, `"tiny"` is faster and makes a few more mistakes. If a page takes too long on your device, try `"tiny"` first. The other settings are described there too.

**Tesseract (optional fallback):** used when the RapidOCR models are missing, or with `"engine": "tesseract"`. It is less accurate, mostly on photos. It uses the English, Filipino and Spanish data that is installed; the Spanish data is what reads *ñ*.

* Download the Tesseract binaries for your operating system (or install via `sudo apt install tesseract-ocr tesseract-ocr-fil tesseract-ocr-spa` on Linux/Raspberry Pi OS).
* Place the folder inside `caecus/bin/` so the path resolves to:

```text
caecus/bin/Tesseract-OCR/
```

### 2. Sherpa-ONNX Speech Models

The app uses one speech model and its language model. Put them in `caecus/models/asr/` and `caecus/models/lang/`, which are already in the repository:

```text
caecus/models/
├── settings.json                   # settings tuned for the model (in the repository)
├── asr/
│   ├── encoder.int8.onnx
│   ├── decoder.onnx
│   ├── joiner.int8.onnx
│   ├── tokens.txt
│   └── second_pass/                # optional, enables two-pass recognition
│       ├── encoder.int8.onnx
│       ├── decoder.onnx
│       ├── joiner.int8.onnx
│       └── tokens.txt
└── lang/                           # optional, language model for the beam search
    ├── with-state.int8.onnx        # streaming pass
    ├── no-state.int8.onnx          # second pass
    └── lodr_2gram.fst
```

The `.onnx` names can differ (for example without `.int8`), as long as they contain `encoder`, `decoder` or `joiner`. The token file must be named `tokens.txt`. `second_pass/` holds the same model exported as non-streaming, with the same four file types.

The model must be a sherpa-onnx **streaming transducer**, with its encoder, decoder and joiner `.onnx` files and `tokens.txt` directly inside `asr/` (not in a subfolder). Pre-built models are listed in the [sherpa-onnx releases](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models). Check the licence of the model you choose.

#### Tuning the speech recognizer

All recognizer settings (threads, decoding method, endpoint silence, language model and so on) have defaults in `caecus/services/asr_settings.py`. `caecus/models/settings.json` overrides them with the values tuned for the current model. Edit that file to change a setting; it only needs the keys that differ from the defaults, for example:

```json
{
  "max_active_paths": 4,
  "rule2_min_trailing_silence": 1.0,
  "punctuation": { "proper_nouns": ["Barangay Malinis"] }
}
```

**Beam search and language model:** both passes use `modified_beam_search` with the language model in `caecus/models/lang/`. The file names and scales are in `settings.json`, with paths relative to `caecus/models/`. The language model only works with the speech model it was trained for, so replace them together. If its files are missing, beam search runs without it. If live text falls behind on a slow device, set `"decoding_method": "greedy_search"` in `settings.json`: the live text then skips the language model, and the second pass still uses it.

**Two-pass recognition:** the streaming model shows words live. At each pause the finished sentence is re-decoded by the non-streaming model in `second_pass/`, which sees the whole sentence and is more accurate, and replaces the live text a moment later. This happens in the background, side by side with listening. If the folder is missing, only the streaming pass runs. Turn it off with `"second_pass": { "enabled": false }`; it is the same for live dictation, audio and video files.

**Threads:** each pass uses 2 threads (`num_threads`, and `num_threads` inside `second_pass`), so together they fill the 4 cores of the Raspberry Pi 5. More threads can be slower. To compare settings on your device, change them in `settings.json` and time a recording:

```bash
python -m caecus.services.engine storage/samples/speech.wav
```

When the model is replaced, update the tuned values in `settings.json` (blank penalties, tail padding, language model scales) to match it.

**Punctuation and capital letters:** the speech model writes plain lower-case text, so each finished sentence gets its capital letters, commas and ending mark from rules, in English and Filipino:

* `caecus/services/punctuation_rules.py` has the word lists: what makes a question ("do you...", "what time...", "isn't it", *ano*, *ba*), what gets "!", where commas go, and which words come before a person's name (*si*, *ni*, *kay*).
* `caecus/services/proper_nouns.txt` has the names of places, people, days, months and brands, written as they should appear (`YouTube`, `LRT`). Add your own there.
* `caecus/services/text_format.py` applies them.

You can also change a list without editing the code, under `"punctuation"` in `settings.json`; it then replaces the whole list. The rules read only the text, so a question said in a flat statement form ("you like it?") cannot be told from a statement.

For English commas, question marks and names, download the [online punctuation model](https://github.com/k2-fsa/sherpa-onnx/releases/tag/punctuation-models) (`sherpa-onnx-online-punct-en-2024-08-06`), put `model.int8.onnx` and `bpe.vocab` in `caecus/models/punct/`, and set `"punctuation": { "model_dir": "punct" }`. It is English only, so sentences with common Filipino words keep using the simple rules.

### 3. liblouis (Grade 2 braille)

Braille output is contracted (Grade 2): Unified English Braille (`en-ueb-g2.ctb`) and Filipino (`fil-g2.ctb`). The Filipino table needs liblouis **3.28 or newer**.

* **Windows:** download `liblouis-<version>-win64.zip` from the [liblouis releases](https://github.com/liblouis/liblouis/releases) (use `win32` for 32-bit Python) and extract it so the paths are:

```text
caecus/bin/liblouis/bin/liblouis.dll
caecus/bin/liblouis/share/liblouis/tables/
```

* **Raspberry Pi OS Trixie or newer:** `sudo apt install liblouis20 liblouis-data`
* **Raspberry Pi OS Bookworm:** the packaged version (3.24) has no Filipino table. Build a newer release from its source `.tar.gz` into the project (replace `/path/to/project`):

```bash
sudo apt install build-essential
./configure --enable-ucs4 --prefix=/path/to/project/caecus/bin/liblouis
make && make install
```

On the Braille screen, **Auto** picks English or Filipino for each paragraph; choose one of them to force it. Saving as `.brf` writes embosser-ready ASCII braille, and `.txt` writes Unicode braille.

---

### 4. Voices (reading the text aloud)

Each voice needs up to about 270 MB of memory. Both are loaded in the background when the app starts, unless **Read new text aloud** is off; then a voice is loaded when it is first used. Settings (speed, threads) are at the top of `caecus/services/read_aloud.py`.

* **Filipino:** put [model.onnx](https://huggingface.co/willwade/mms-tts-multilingual-models-onnx/resolve/main/tgl/model.onnx) and [tokens.txt](https://huggingface.co/willwade/mms-tts-multilingual-models-onnx/resolve/main/tgl/tokens.txt) in `caecus/models/tts/filipino/`. This is Meta's MMS voice, licensed CC BY-NC 4.0: **non-commercial use only**.
* **English, mixed sentences and numbers:** extract [Supertonic 3](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2) and put its files directly in `caecus/models/tts/english/` (OpenRAIL-M license).

The Raspberry Pi 5 has no headphone jack, so it needs a USB, Bluetooth or HDMI speaker.

## Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/KyleFranzR/multimodal-transcription-app.git
   cd multimodal-transcription-app
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install the project along with its dependencies using `pip`:**
   ```bash
   pip install -e .
   ```

   Use the editable (`-e`) install: the app looks for the models and binaries inside the project folder.

4. **Install the system packages (not installed by pip):**

   *Raspberry Pi:*
```bash
   sudo apt update
   sudo apt install ffmpeg tesseract-ocr tesseract-ocr-fil tesseract-ocr-spa libportaudio2 python3-tk fonts-dejavu
```

   *Windows:*
```bash
   winget install Gyan.FFmpeg
   winget install UB-Mannheim.TesseractOCR
```

   These are needed for audio and video files (FFmpeg), the fallback for reading images (Tesseract),
   microphone recording (`libportaudio2`) and the braille characters (`fonts-dejavu`).
   On Windows, close and reopen the terminal afterwards.

5. **Run the app: (with New UI)**
```bash
   python main.py
```

6. **Microphone (Speak option):**

   On the Import screen, pick your microphone from the dropdown beside *Speak or type*.
   Leave it on *System default* to use the system's default input device.

   Press **Speak** and the words appear in the text box as you talk. Press **Stop**, correct the
   text if needed, then press **Use this text**.

---

## Usage

Run these from the project root with the virtual environment active (after `pip install -e .`). The app starts in fullscreen kiosk mode; press `Ctrl+Alt+Q` to exit.

```bash
python main.py
```

`python -m caecus.ui.app` and the `caecus` command start the same app.

To test in a window instead of fullscreen, set `CAECUS_GEOMETRY`, for example `CAECUS_GEOMETRY=1024x600 python main.py`.

### Feature status

| Feature | Status |
|---|---|
| Live microphone transcription | Yes |
| Image, document (including tables) and audio files | Yes. Text inside pictures in Office and HTML files is not read |
| Video files | Yes |
| Preview before converting | Full-screen step |
| Copy and save the text | Yes |
| Typed text input | Yes |
| Reading the text aloud | Yes, Filipino and English |
| Braille output | Grade 2, English and Filipino |

Audio preview plays through `ffplay` (`sudo apt install ffmpeg` on Raspberry Pi OS).

---

## Configuration

Settings such as audio sample rates (`16000 Hz`), chunk sizing, and binary pathing logic are centralized in `caecus/config.py`.

* **Windows:** Dynamically checks `caecus/bin/Tesseract-OCR/tesseract.exe` or system installations (`C:\Program Files\Tesseract-OCR\tesseract.exe`), then `PATH`.
* **Linux / Raspberry Pi OS:** Uses a project-local binary inside `caecus/bin/`, or the installed `tesseract` command.

---

## License

This project is licensed under the [MIT License](LICENSE).