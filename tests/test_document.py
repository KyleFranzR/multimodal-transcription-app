import docx
import pymupdf
import pytest

from caecus import config
from caecus.processors.document import DocumentProcessor, read_text_file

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
    if not config.TESSERACT_CMD:
        pytest.skip("Tesseract not installed")
    assert DocumentProcessor().process("storage/samples/scan.pdf") == FOX


def test_blank_and_locked_pdf(tmp_path):
    pdf = pymupdf.open()
    pdf.new_page()
    pdf.save(tmp_path / "blank.pdf")
    pdf.save(tmp_path / "locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    assert DocumentProcessor().process(str(tmp_path / "blank.pdf")) == ""
    with pytest.raises(RuntimeError, match="password"):
        DocumentProcessor().process(str(tmp_path / "locked.pdf"))
