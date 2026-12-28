import codecs
from pathlib import Path

import pytesseract
from PIL import Image

from caecus.processors.image import configure_tesseract

MAX_SCAN_PIXELS = 2400  # longest side for OCR. Bigger is slow on the Pi; much smaller garbles small print


def read_text_file(path) -> str:
    """Text of a .txt file saved as UTF-8, UTF-16 (Notepad "Unicode") or Windows-1252."""
    data = Path(path).read_bytes()
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="ignore")
    text = data.decode("utf-8-sig", errors="ignore")
    if text.isascii() and not data.isascii() and not data.startswith(codecs.BOM_UTF8):
        text = data.decode("cp1252", errors="ignore")  # none of its accented letters were valid UTF-8
    return text


def _docx_blocks(document):
    """Paragraphs and table rows, in the order they appear."""
    from docx.table import Table
    for block in document.iter_inner_content():
        if not isinstance(block, Table):
            yield block.text
            continue
        for row in block.rows:
            cells = {cell._tc: cell.text.strip() for cell in row.cells}  # a merged cell is listed repeatedly
            yield " | ".join(text for text in cells.values() if text)


class DocumentProcessor:
    supported_extensions = {".docx", ".pdf", ".txt"}

    def __init__(self):
        configure_tesseract()

    def process(self, file_path: str, progress_callback=None, is_cancelled=None) -> str:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Document file not found: {file_path}")

        ext = path.suffix.lower()
        if ext == ".pdf":
            return self._extract_pdf(path, progress_callback, is_cancelled)
        if ext == ".txt":
            text = read_text_file(path).strip()
        elif ext == ".docx":
            import docx
            blocks = (block.strip() for block in _docx_blocks(docx.Document(path)))
            text = "\n\n".join(block for block in blocks if block)
        else:
            raise ValueError(f"Unsupported document extension: {ext}")
        if progress_callback:
            progress_callback(1.0)
        return text

    def _extract_pdf(self, path: Path, progress_callback, is_cancelled) -> str:
        import pymupdf

        # Without this flag "fi" and "fl" can come out as single characters that braille has no sign for.
        flags = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES
        texts = []
        with pymupdf.open(path) as pdf:
            if pdf.needs_pass:
                raise RuntimeError("the PDF is protected with a password")
            for number, page in enumerate(pdf, start=1):
                if is_cancelled and is_cancelled():
                    return ""
                text = page.get_text(flags=flags).strip() or self._ocr_page(page)
                if text:
                    texts.append(text)
                if progress_callback:
                    progress_callback(number / len(pdf))
        return "\n\n".join(texts)

    @staticmethod
    def _ocr_page(page) -> str:
        """Read a page without text (a scan) with Tesseract."""
        import pymupdf

        zoom = min(MAX_SCAN_PIXELS / max(page.rect.width, page.rect.height), 300 / 72)
        picture = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY, alpha=False)
        if picture.is_unicolor:
            return ""  # blank page
        image = Image.frombytes("L", (picture.width, picture.height), picture.samples)
        try:
            return pytesseract.image_to_string(image, config="--oem 1 --psm 3 -c tessedit_do_invert=0").strip()
        except pytesseract.TesseractNotFoundError:
            # Without this the PDF would just look empty
            raise RuntimeError("Tesseract is not installed, so scanned PDF pages cannot be read") from None
