"""Text of .txt, .doc(x), .ppt(x) and .html files, one block (paragraph or table row) at a time."""
import codecs
import re
from html.parser import HTMLParser
from pathlib import Path

CELL_SEPARATOR = " | "
_OLD_OFFICE = b"\xd0\xcf\x11\xe0"  # .doc and .ppt, and also a .docx or .pptx with a password


def read_text_file(path) -> str:
    """Text of a file saved as UTF-8, UTF-16 (Notepad "Unicode") or Windows-1252."""
    data = Path(path).read_bytes()
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="ignore")
    text = data.decode("utf-8-sig", errors="ignore")
    if text.isascii() and not data.isascii() and not data.startswith(codecs.BOM_UTF8):
        text = data.decode("cp1252", errors="ignore")  # none of its accented letters were valid UTF-8
    return text


# ---- Word -----------------------------------------------------------------
def _docx_blocks(path):
    import docx
    from docx.table import Table
    for block in docx.Document(path).iter_inner_content():
        if not isinstance(block, Table):
            yield block.text
            continue
        for row in block.rows:
            cells = {cell._tc: cell.text.strip() for cell in row.cells}  # a merged cell is listed repeatedly
            yield CELL_SEPARATOR.join(text for text in cells.values() if text)


# ---- PowerPoint -----------------------------------------------------------
def _pptx_blocks(path):
    import pptx
    from pptx.enum.shapes import PP_PLACEHOLDER

    def shape_blocks(shapes):
        for shape in shapes:
            if hasattr(shape, "shapes"):  # a group
                yield from shape_blocks(shape.shapes)
            elif getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    cells = (cell.text.strip() for cell in row.cells if not cell.is_spanned)
                    yield CELL_SEPARATOR.join(text for text in cells if text)
            elif shape.is_placeholder and shape.placeholder_format.type == PP_PLACEHOLDER.SLIDE_NUMBER:
                continue
            elif shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    yield paragraph.text.replace("\v", "\n")

    for slide in pptx.Presentation(path).slides:
        yield from shape_blocks(slide.shapes)


# ---- HTML -----------------------------------------------------------------
class _HTMLText(HTMLParser):
    SKIP = {"script", "style", "template", "title"}
    BLOCKS = {"address", "article", "aside", "blockquote", "body", "dd", "div", "dl", "dt", "figcaption", "figure",
              "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p",
              "pre", "section", "table", "tr", "ul"}

    def __init__(self):
        super().__init__()  # also turns &amp; and the like into characters
        self.blocks, self._text, self._skip, self._cells = [], "", "", 0

    def _end_block(self):
        lines = (" ".join(line.split()) for line in self._text.split("\v"))
        self.blocks.append("\n".join(line for line in lines if line))
        self._text, self._cells = "", 0

    def handle_starttag(self, tag, attrs):
        if self._skip:
            return
        if tag in self.SKIP:
            self._skip = tag
        elif tag == "br":
            self._text += "\v"
        elif tag in ("td", "th"):
            self._text += CELL_SEPARATOR if self._cells else ""
            self._cells += 1
        elif tag == "img":
            self._text += f" {dict(attrs).get('alt') or ''} "
        elif tag in self.BLOCKS and not (self._cells and tag != "tr"):  # a <p> in a cell stays in its row
            self._end_block()
        elif tag in self.BLOCKS:
            self._text += " "

    def handle_endtag(self, tag):
        if self._skip:
            self._skip = "" if tag == self._skip else self._skip
        elif tag in ("tr", "table") or (tag in self.BLOCKS and not self._cells):
            self._end_block()
        elif tag in self.BLOCKS:
            self._text += " "

    def handle_data(self, data):
        if not self._skip:
            self._text += re.sub(r"\s", " ", data)


def _html_blocks(path):
    parser = _HTMLText()
    parser.feed(read_text_file(path))
    parser.close()
    parser._end_block()
    return parser.blocks


# ---- Word and PowerPoint 97-2003 -------------------------------------------
def _old_office_blocks(path):
    from caecus.processors.old_office import old_office_blocks
    return old_office_blocks(path)


# ---- all ------------------------------------------------------------------
_READERS = {".docx": _docx_blocks, ".pptx": _pptx_blocks,
            ".doc": _old_office_blocks, ".ppt": _old_office_blocks,
            ".html": _html_blocks, ".htm": _html_blocks}
EXTENSIONS = {".txt", *_READERS}


def text_blocks(path):
    """Yield the non-empty blocks of a document."""
    ext = Path(path).suffix.lower()
    if ext == ".txt":
        blocks = [read_text_file(path)]
    else:
        with open(path, "rb") as file:
            start = file.read(5)
        is_old = start.startswith(_OLD_OFFICE)
        if ext in (".docx", ".pptx") and is_old:
            raise RuntimeError("the file has a password or is an old Office file with a new name")
        if ext in (".doc", ".ppt") and start.startswith(b"PK"):
            ext += "x"  # really a .docx or .pptx
        elif ext in (".doc", ".ppt") and not is_old:
            raise RuntimeError(f"this is not a real {ext} file; open it in Office and save it as {ext}x")
        blocks = _READERS[ext](path)
    for block in blocks:
        if block.strip():
            yield block.strip()
