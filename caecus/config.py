import shutil
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
MODELS_DIR = PACKAGE_DIR / "models"

# Audio Settings
SAMPLE_RATE = 16000
AUDIO_CHUNK_SIZE = 16000  # 1 second at 16kHz: how often a file transcription reports progress and checks for cancel

IS_WINDOWS = sys.platform.startswith("win")


def find_tesseract():
    """(program, tessdata folder). The folder is None when Tesseract knows its own location."""
    name = "tesseract.exe" if IS_WINDOWS else "tesseract"
    candidates = list((PACKAGE_DIR / "bin").rglob(name))  # inside the project first
    if IS_WINDOWS:
        candidates += [Path(r"C:\Program Files\Tesseract-OCR") / name,
                       Path(r"C:\Program Files (x86)\Tesseract-OCR") / name]
    for path in candidates:
        if path.is_file():
            tessdata = path.parent / "tessdata"
            return path, tessdata if tessdata.is_dir() else None
    installed = shutil.which(name)
    return (Path(installed) if installed else None), None


TESSERACT_CMD, TESSDATA_PREFIX = find_tesseract()
