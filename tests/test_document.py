import docx
import pptx
import pymupdf
import pytest

from caecus import config
from caecus.processors.document import DocumentProcessor
from caecus.processors.image import ImageProcessor
from caecus.processors.text_blocks import read_text_file, text_blocks

OCR_MODEL = config.MODELS_DIR / "ocr" / "PP-OCRv6_rec_small.onnx"
FOX = "The quick brown fox jumps over the lazy dog 1234567890"


@pytest.mark.parametrize("data, expected", [
    ("Niño".encode("utf-8"), "Niño"),
    ("Niño".encode("utf-8-sig"), "Niño"),
    ("Niño".encode("utf-16"), "Niño"),
    ("Niño – “café”".encode("cp1252"), "Niño – “café”"),
    ("Niño".encode("utf-8") + b"\xff", "Niño"),  # one damaged byte
    (b"", ""),
])
def test_text_encodings(tmp_path, data, expected):
    path = tmp_path / "a.txt"
    path.write_bytes(data)
    assert read_text_file(path) == expected


def test_docx_tables_keep_their_place(tmp_path):
    document = docx.Document()
    document.add_paragraph("Before")
    table = document.add_table(rows=2, cols=2)
    for index, cell in enumerate(c for row in table.rows for c in row.cells):
        cell.text = f"c{index}"
    table.rows[1].cells[0].merge(table.rows[1].cells[1]).text = "merged"
    document.add_paragraph("After")
    path = tmp_path / "a.docx"
    document.save(path)
    assert DocumentProcessor().process(str(path)) == "Before\n\nc0 | c1\n\nmerged\n\nAfter"


def test_pdf_text():
    assert DocumentProcessor().process("storage/samples/text.pdf") == FOX


def test_scanned_pdf():
    if not (config.TESSERACT_CMD or OCR_MODEL.is_file()):
        pytest.skip("no OCR engine installed")
    assert DocumentProcessor().process("storage/samples/scan.pdf") == FOX


def test_blank_and_locked_pdf(tmp_path):
    pdf = pymupdf.open()
    pdf.new_page()
    pdf.save(tmp_path / "blank.pdf")
    pdf.save(tmp_path / "locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    assert DocumentProcessor().process(str(tmp_path / "blank.pdf")) == ""
    with pytest.raises(RuntimeError, match="password"):
        DocumentProcessor().process(str(tmp_path / "locked.pdf"))


def test_pptx(tmp_path):
    deck = pptx.Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[5])
    slide.shapes.title.text = "Title"
    group = slide.shapes.add_group_shape()
    group.shapes.add_textbox(0, 0, 100, 100).text_frame.text = "In a group"
    table = slide.shapes.add_table(1, 2, 0, 0, 100, 100).table
    table.cell(0, 0).text, table.cell(0, 1).text = "a", "b"
    slide.notes_slide.notes_text_frame.text = "Notes"
    deck.slides.add_slide(deck.slide_layouts[5]).shapes.title.text = "Second"
    path = tmp_path / "a.pptx"
    deck.save(path)
    assert DocumentProcessor().process(str(path)) == "Title\n\nIn a group\n\na | b\n\nSecond"


def test_doc():
    assert DocumentProcessor().process("storage/samples/text.doc").split("\n\n") == [
        "Heading Niño", "Emoji 😀 and ₱100 “quoted”", "Line one\nline two", "a link",
        "Name | Quiz | Exam", "Ana\nCruz | 95", "Ben | 88", "After the table", "Page two"]


def test_ppt():
    assert DocumentProcessor().process("storage/samples/slides.ppt").split("\n\n") == [
        "Second", "c1 | c2", "c3 | c4", "Title Niño", "Point 1", "Point 2", "Text box ₱5"]


def test_doc_problems(tmp_path):
    data = bytearray(open("storage/samples/text.doc", "rb").read())
    broken, locked, rtf = tmp_path / "broken.doc", tmp_path / "locked.doc", tmp_path / "rtf.doc"
    broken.write_bytes(data[:len(data) // 3])
    data[data.index(b"\xec\xa5\xc1\x00") + 0x0B] |= 1  # the "encrypted" flag
    locked.write_bytes(data)
    rtf.write_bytes(b"{\\rtf1 hello}")
    for path, message in ((broken, "damaged"), (locked, "password"), (rtf, "not a real .doc")):
        with pytest.raises(RuntimeError, match=message):
            list(text_blocks(path))


def test_docx_named_doc(tmp_path):
    document = docx.Document()
    document.add_paragraph("Hello")
    document.save(tmp_path / "a.doc")
    assert list(text_blocks(tmp_path / "a.doc")) == ["Hello"]


def test_html(tmp_path):
    path = tmp_path / "a.html"
    path.write_text("""<!DOCTYPE html><html><head><title>Tab</title><style>p{color:red}</style>
        <script>if (a < b) { x("<p>no</p>") }</script><body><h1>Big
        title</h1><p>One &amp; <b>two</b>, <i>t</i>hree<br>next line<p>Unclosed<ul><li>Item<li>Niño</ul>
        <table><tr><th>A</th><th>B</th></tr><tr><td><p>1</p></td><td>2</td></tr></table>
        <img src="x.png" alt="A cat"></body></html>""", encoding="utf-8")
    assert DocumentProcessor().process(str(path)).split("\n\n") == [
        "Big title", "One & two, three\nnext line", "Unclosed", "Item", "Niño", "A | B", "1 | 2", "A cat"]


def test_office_file_with_password(tmp_path):
    path = tmp_path / "a.pptx"
    path.write_bytes(b"\xd0\xcf\x11\xe0" + b"\0" * 100)
    with pytest.raises(RuntimeError, match="password"):
        list(text_blocks(path))


@pytest.mark.parametrize("name", ["plain.webp", "plain.heic"])
def test_image_formats(name):
    if not (config.TESSERACT_CMD or OCR_MODEL.is_file()):
        pytest.skip("no OCR engine installed")
    assert ImageProcessor().process(f"storage/samples/{name}") == FOX
