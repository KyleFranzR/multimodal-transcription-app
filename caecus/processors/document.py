from pathlib import Path

import pytesseract
from PIL import Image

from caecus.processors.image import configure_tesseract
from caecus.processors.text_blocks import EXTENSIONS, text_blocks

MAX_SCAN_PIXELS = 2400  # longest side for OCR. Bigger is slow on the Pi; much smaller garbles small print


class DocumentProcessor:
    supported_extensions = {".pdf", *EXTENSIONS}

    def __init__(self):
        configure_tesseract()

    def process(self, file_path: str, progress_callback=None, is_cancelled=None) -> str:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Document file not found: {file_path}")

        ext = path.suffix.lower()
        if ext == ".pdf":
            return self._extract_pdf(path, progress_callback, is_cancelled)
        if ext not in self.supported_extensions:
            raise ValueError(f"Unsupported document extension: {ext}")
        blocks = []
        for block in text_blocks(path):
            if is_cancelled and is_cancelled():
                return ""
            blocks.append(block)
        if progress_callback:
            progress_callback(1.0)
        return "\n\n".join(blocks)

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
