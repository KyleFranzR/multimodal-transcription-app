"""Text recognition for images and scanned PDF pages.

RapidOCR (PP-OCR models in caecus/models/ocr/) is used when it is installed; otherwise Tesseract.
"""
import logging
import math
import os
import threading
from statistics import median

import numpy as np
import pytesseract
from PIL import Image

from caecus import config

log = logging.getLogger(__name__)

SETTINGS = {
    "engine": "rapidocr",  # or "tesseract" (less accurate; also used when the RapidOCR models are missing)
    "model": "small",  # or "tiny" (several times faster, a few more mistakes)
    "num_threads": 2,  # leaves cores of the Raspberry Pi 5 free for the GUI
    "max_side": 2000,  # larger images are made smaller, in pixels; lower is faster but loses small print
}

MODEL_FILES = {  # "{}" is the "model" setting: small or tiny
    "Det": "PP-OCRv6_det_{}.onnx",  # finds the lines of text
    "Cls": "ch_ppocr_mobile_v2.0_cls_mobile.onnx",  # turns upside-down lines
    "Rec": "PP-OCRv6_rec_{}.onnx",  # reads a line
}
TESSERACT_LANGUAGES = ("spa", "fil", "eng")  # Spanish first: the other two misread the ñ of Filipino names

# The models also know Chinese, so punctuation can come out as its full-width form, which braille has no sign for.
_ASCII = {code: code - 0xFEE0 for code in range(0xFF01, 0xFF5F)} | {0x3000: " ", 0x3002: "."}

_lock = threading.Lock()
_reader = None


class _Cancelled(Exception):
    pass


def read_text(image, progress=None, is_cancelled=None):
    """The text in a PIL image, in reading order, with a blank line between paragraphs.

    progress(ratio) is called while reading, and is_cancelled() stops it, which returns "". Both work per line
    with RapidOCR; Tesseract reads the whole image at once.
    """
    global _reader
    with _lock:  # the models are loaded once, at the first image, and shared
        if _reader is None:
            _reader = _load()
        try:
            return _reader(image, progress or (lambda ratio: None), is_cancelled or (lambda: False))
        except _Cancelled:
            return ""


def _load():
    if SETTINGS["engine"] != "tesseract":
        try:
            return _rapidocr(SETTINGS)
        except Exception as exc:  # not installed, a model file is missing, or a wrong setting
            log.warning("Reading images with Tesseract, which is less accurate: %s", exc)
    return _tesseract(SETTINGS)


def _rapidocr(settings):
    files = {step: config.MODELS_DIR / "ocr" / name.format(settings["model"])
             for step, name in MODEL_FILES.items()}
    missing = [str(path) for path in files.values() if not path.is_file()]
    if missing:  # checked here because RapidOCR would try to download them
        raise FileNotFoundError("missing " + ", ".join(missing))

    from rapidocr import ModelType, RapidOCR

    size = ModelType(settings["model"])
    engine = RapidOCR(params={
        "Global.log_level": "error",
        "Global.max_side_len": settings["max_side"],
        "EngineConfig.onnxruntime.intra_op_num_threads": settings["num_threads"],
        "Det.model_type": size,
        "Rec.model_type": size,
        "Rec.rec_batch_num": 1,  # on a CPU, one line at a time is faster and needs less memory
        **{f"{step}.model_path": str(path) for step, path in files.items()},
    })

    # A full page takes many seconds, so hook into the reading of each line, for progress and Cancel.
    lines = {}
    read_lines, infer = engine.recognize_txt, engine._load_rec_model().session.infer_argmax

    def recognize(pictures):
        lines.update(total=len(pictures), done=0)
        return read_lines(pictures)

    def infer_line(batch):
        if lines["is_cancelled"]():
            raise _Cancelled
        result = infer(batch)
        lines["done"] += 1
        lines["progress"](0.3 + 0.7 * lines["done"] / lines["total"])  # finding the lines was about a third
        return result

    engine.recognize_txt = recognize
    engine._load_rec_model().session.infer_argmax = infer_line

    def read(image, progress, is_cancelled):
        lines.update(progress=progress, is_cancelled=is_cancelled)
        result = engine(np.asarray(_pad(image.convert("RGB")))[:, :, ::-1].copy())  # it expects BGR
        if result.boxes is None or not result.txts:
            return ""
        return arrange(result.boxes, [text.translate(_ASCII) for text in result.txts])

    return read


def _pad(image):
    """Add space above and below a wide strip, such as one line of text. RapidOCR enlarges images by their
    short side, so a strip would become huge, which is several times slower and less accurate."""
    width, height = image.size
    if height >= width * 3 // 4:
        return image
    page = Image.new("RGB", (width, width * 3 // 4), image.getpixel((0, 0)))
    page.paste(image, (0, (page.height - height) // 2))
    return page


def _tesseract(settings):
    if not config.TESSERACT_CMD:
        raise RuntimeError("Text in images cannot be read: the OCR models are not in caecus/models/ocr/ "
                           "and Tesseract is not installed")
    os.environ["OMP_THREAD_LIMIT"] = str(settings["num_threads"])
    pytesseract.pytesseract.tesseract_cmd = str(config.TESSERACT_CMD)
    if config.TESSDATA_PREFIX:
        os.environ["TESSDATA_PREFIX"] = str(config.TESSDATA_PREFIX)
    installed = pytesseract.get_languages()
    languages = "+".join(lang for lang in TESSERACT_LANGUAGES if lang in installed) or None

    def read(image, _progress, is_cancelled):
        if is_cancelled():
            raise _Cancelled
        gray = image.convert("L")
        if max(gray.size) < 1000:  # small text OCRs badly; enlarge
            gray = gray.resize((gray.width * 2, gray.height * 2))
        return pytesseract.image_to_string(gray, lang=languages, config="--oem 1 --psm 3").strip()

    return read


# ---- Reading order: RapidOCR returns loose pieces of text with their corners ----

class _Piece:
    def __init__(self, box, text, cos, sin):
        # Turn the corners back by the tilt of the page, so that a line is level.
        xs = [x * cos + y * sin for x, y in box]
        ys = [y * cos - x * sin for x, y in box]
        self.text = text.strip()
        self.left, self.right = min(xs), max(xs)
        self.middle = (min(ys) + max(ys)) / 2
        self.height = max(1.0, (math.dist(box[0], box[3]) + math.dist(box[1], box[2])) / 2)
        self.top, self.bottom = self.middle - self.height / 2, self.middle + self.height / 2


def arrange(boxes, texts):
    """Join pieces into lines, and put columns after each other. boxes: 4 corners each, clockwise from top left."""
    boxes = [[(float(x), float(y)) for x, y in box] for box in boxes]
    wide = [box for box in boxes if math.dist(box[0], box[1]) > 3 * math.dist(box[0], box[3])]
    tilt = median(math.atan2(b[1][1] - b[0][1], b[1][0] - b[0][0]) for b in wide) if wide else 0.0
    pieces = [_Piece(box, text, math.cos(tilt), math.sin(tilt)) for box, text in zip(boxes, texts) if text.strip()]
    rows = _rows(pieces)
    blocks, plain, start = [], [], 0
    while start < len(rows):
        for end in range(len(rows), start + 2, -1):  # the longest part of the page that is set in columns
            columns = _columns([piece for row in rows[start:end] for piece in row])
            if columns:
                blocks += [_paragraphs(plain)] if plain else []
                blocks += [_paragraphs(_rows(column)) for column in columns]
                plain, start = [], end
                break
        else:
            plain.append(rows[start])
            start += 1
    blocks += [_paragraphs(plain)] if plain else []
    return "\n\n".join(blocks)


def _rows(pieces):
    """Pieces at the same height form a line, from left to right."""
    rows = []
    for piece in sorted(pieces, key=lambda p: p.middle):
        if rows and piece.middle - median(p.middle for p in rows[-1]) < 0.5 * min(piece.height, rows[-1][0].height):
            rows[-1].append(piece)
        else:
            rows.append([piece])
    return [sorted(row, key=lambda p: p.left) for row in rows]


def _is_column(pieces):
    """Several long lines. Short ones are the cells of a table or form, which is read row by row."""
    return len(pieces) >= 3 and median((p.right - p.left) / p.height for p in pieces) >= 8


def _columns(pieces):
    """The pieces split at the empty strips between columns of text, or None if there are no columns."""
    pieces = sorted(pieces, key=lambda p: p.left)
    edge = pieces[0].right
    for i, piece in enumerate(pieces[1:], start=1):
        if piece.left - edge > 0.5 * piece.height:
            left, right = pieces[:i], pieces[i:]
            side_by_side = (max(min(p.top for p in left), min(p.top for p in right))
                            < min(max(p.bottom for p in left), max(p.bottom for p in right)))
            if side_by_side and _is_column(left) and _is_column(right):
                return [left] + (_columns(right) or [right])
        edge = max(edge, piece.right)
    return None


def _paragraphs(rows):
    """Lines of text, with a blank line where the space between them is clearly larger than usual."""
    gaps = [min(p.top for p in below) - max(p.bottom for p in above) for above, below in zip(rows, rows[1:])]
    usual = median(gaps) if gaps else 0
    text = ""
    for i, row in enumerate(rows):
        if i:
            height = median(p.height for p in row)
            text += "\n\n" if gaps[i - 1] > max(0.6 * height, usual + 0.4 * height) else "\n"
        text += " ".join(p.text for p in row)
    return text
