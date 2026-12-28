"""Text in images: reading order, choice of engine, and accuracy on a photo-like page."""
import math

import pymupdf
import pytest
from PIL import Image

from caecus import config
from caecus.services import ocr


def box(left, top, width, height=20, tilt=0.0):
    corners = [(left, top), (left + width, top), (left + width, top + height), (left, top + height)]
    cos, sin = math.cos(tilt), math.sin(tilt)
    return [(x * cos - y * sin, x * sin + y * cos) for x, y in corners]


def picture(*lines):
    """Lines of text as an image. Drawn by PyMuPDF, because the font built into Pillow has no ñ."""
    sheet = pymupdf.open().new_page(width=360, height=40 + 24 * len(lines))
    sheet.insert_text((20, 35), lines, fontsize=14)
    pixels = sheet.get_pixmap(dpi=200)
    return Image.frombytes("RGB", (pixels.width, pixels.height), pixels.samples)


def page(*items, tilt=0.0):
    """items: (text, left, top, width)"""
    return ocr.arrange([box(*item[1:], tilt=tilt) for item in items], [item[0] for item in items])


@pytest.mark.parametrize("tilt", [0.0, 0.05, -0.05])
def test_columns_are_read_one_after_the_other(tilt):
    left = [(f"left {i}", 0, 100 + 30 * i, 300) for i in range(4)]
    right = [(f"right {i}", 350, 110 + 30 * i, 300) for i in range(4)]
    mixed = [item for pair in zip(left, right) for item in pair]
    text = page(("Title over both", 150, 0, 350), *mixed, ("Footer over both", 100, 300, 450), tilt=tilt)
    assert text == ("Title over both\n\nleft 0\nleft 1\nleft 2\nleft 3\n\n"
                    "right 0\nright 1\nright 2\nright 3\n\nFooter over both")


def test_tables_are_read_row_by_row():
    cells = [(f"{name}{row}", left, 30 * row, 60) for row in range(4) for name, left in (("b", 300), ("a", 0))]
    assert page(*cells) == "a0 b0\na1 b1\na2 b2\na3 b3"


def test_blank_line_between_paragraphs():
    lines = [(str(i), 0, top, 400) for i, top in enumerate((0, 30, 60, 130, 160))]
    assert page(*lines) == "0\n1\n2\n\n3\n4"


def test_nothing_to_arrange():
    assert ocr.arrange([], []) == "" and page((" ", 0, 0, 50)) == ""


def test_missing_models_fall_back_to_tesseract(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(ocr, "_tesseract", lambda settings: "tesseract")
    assert ocr._load() == "tesseract"


def test_no_engine_at_all(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(config, "TESSERACT_CMD", None)
    with pytest.raises(RuntimeError, match="cannot be read"):
        ocr._load()


@pytest.mark.parametrize("size", ["small", "tiny"])
def test_reads_filipino_on_a_tilted_page(size):
    if not (config.MODELS_DIR / "ocr" / ocr.MODEL_FILES["Rec"].format(size)).is_file():
        pytest.skip("OCR models not installed")
    image = picture("Magandang umaga po sa lahat.", "Si Niña Muñoz ito.").rotate(3, fillcolor="white")
    read = ocr._rapidocr({**ocr.SETTINGS, "model": size})
    assert read(image, print, bool) == "Magandang umaga po sa lahat.\nSi Niña Muñoz ito."
    assert read(Image.new("RGB", (400, 300), "white"), print, bool) == ""


def test_progress_and_cancel():
    if not (config.MODELS_DIR / "ocr" / ocr.MODEL_FILES["Rec"].format(ocr.SETTINGS["model"])).is_file():
        pytest.skip("OCR models not installed")
    image, progress = picture("Unang linya", "Ikalawang linya", "Ikatlong linya"), []
    assert ocr.read_text(image, progress.append) == "Unang linya\nIkalawang linya\nIkatlong linya"
    assert len(progress) == 3 and progress == sorted(progress) and progress[-1] == pytest.approx(1.0)
    progress.clear()
    assert ocr.read_text(image, progress.append, lambda: len(progress) >= 1) == ""
    assert len(progress) == 1
    assert ocr.read_text(image).startswith("Unang")  # and it still works afterwards


def test_wide_strips_are_padded():
    strip = Image.new("RGB", (400, 40), "navy")
    assert ocr._pad(strip).size == (400, 300) and ocr._pad(strip).getpixel((5, 5)) == strip.getpixel((0, 0))
    assert ocr._pad(Image.new("RGB", (400, 400))).size == (400, 400)


def test_tesseract_reads_enye():
    if not config.TESSERACT_CMD:
        pytest.skip("Tesseract not installed")
    import pytesseract
    read = ocr._tesseract(ocr.SETTINGS)
    if "spa" not in pytesseract.get_languages():
        pytest.skip("Spanish data not installed")
    assert read(picture("Si Niña Muñoz ay guro."), print, bool) == "Si Niña Muñoz ay guro."
