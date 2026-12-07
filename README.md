# multimodal-transcription-app
Transcribes spoken speech and files such as documents, image, video, and audio.

---

## Features

* **Real-Time Audio Streaming:** Low-latency live microphone transcription via `sherpa-onnx`.
* **Multimodal File Processing:** Supports documents (`.docx`, `.pdf`), images (`.png`, `.jpg`, `.bmp` via Tesseract OCR), audio files (`.wav`, `.mp3`), and video files (`.mp4`, `.mov`).
* **Fully Offline & Edge-Native:** Designed for local inference with zero cloud dependency.

---

## System Requirements

* **Hardware:** Raspberry Pi 5 (or x86_64 Windows/Linux host for development).
* **OS:** Raspberry Pi OS 64-bit (Bookworm) or Linux / Windows.
* **Python:** `>= 3.10`

---

## External Binaries & Models Setup

Because large binaries and models are excluded from version control, you must place them inside the project directories before running the app.

### 1. Tesseract OCR

* Download the Tesseract binaries for your operating system (or install via `sudo apt install tesseract-ocr` on Linux/Raspberry Pi OS).
* Place the folder inside `caecus/bin/` so the path resolves to:

```text
caecus/bin/Tesseract-OCR/
```

### 2. Sherpa-ONNX Speech Model

1. Download [sherpa-onnx-nemo-streaming-fast-conformer-transducer-en-480ms-int8.tar.bz2](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-streaming-fast-conformer-transducer-en-480ms-int8.tar.bz2).
2. Extract the archive into `caecus/models/` so the path looks like this:

```text
caecus/models/sherpa-onnx-nemo-streaming-fast-conformer-transducer-en-480ms-int8/
```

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

## Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/KyleFranzR/caecus.git
   cd caecus
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install the project along with its dependencies using `pip`:**
   ```bash
   pip install .
   ```

   *For editable development mode:*
   ```bash
   pip install -e .
   ```

4. **Install the system packages (not installed by pip):**

   *Raspberry Pi:*
```bash
   sudo apt update
   sudo apt install ffmpeg tesseract-ocr libportaudio2 libsndfile1 python3-tk fonts-dejavu
```

   *Windows:*
```bash
   winget install Gyan.FFmpeg
   winget install UB-Mannheim.TesseractOCR
```

   These are needed for audio/video preview (FFmpeg), reading text from images (Tesseract),
   microphone recording (`libportaudio2`) and the braille characters (`fonts-dejavu`).
   On Windows, close and reopen the terminal afterwards.

5. **Run the app: (with New UI)**
```bash
   python main.py
```

6. **Microphone (Speak option):**

   On the Import screen, pick your microphone from the dropdown beside *Transcribe speech*.
   Leave it on *System default* to use the system's default input device.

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
| Live microphone transcription | Planned |
| Image, document and audio files | Yes |
| Video files | Yes (still-frame preview, playback planned) |
| Preview before converting | Full-screen step |
| Copy and save the text | Yes |
| Typed text input | Yes |
| Braille output | Grade 2, English and Filipino |

Audio preview plays through `ffplay` (`sudo apt install ffmpeg` on Raspberry Pi OS).

---

## Configuration

Settings such as audio sample rates (`16000 Hz`), chunk sizing, and binary pathing logic are centralized in `caecus/config.py`.

* **Windows:** Dynamically checks `caecus/bin/Tesseract-OCR/tesseract.exe` or system installations (`C:\Program Files\Tesseract-OCR\tesseract.exe`).
* **Linux / Raspberry Pi OS:** Uses system paths (`/usr/bin/tesseract`) or project-local binaries inside `caecus/bin/`.

---

## License

This project is licensed under the [MIT License](LICENSE).