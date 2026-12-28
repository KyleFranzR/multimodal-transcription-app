"""Text of Word 97-2003 (.doc) and PowerPoint 97-2003 (.ppt) files, read straight from the binary format.

Offsets and record numbers are from Microsoft's published [MS-DOC] and [MS-PPT] specifications.
"""
import re
from struct import error as StructError
from struct import unpack_from

import olefile

PASSWORD = "the file is protected with a password"
DAMAGED = "the file is damaged or not a Word/PowerPoint 97-2003 file"


def _open(path, stream):
    """The OLE file, after checking that it holds the main stream of the format."""
    ole = olefile.OleFileIO(str(path))
    if ole.exists(stream):
        return ole
    encrypted = ole.exists("EncryptedPackage")  # a .docx or .pptx with a password
    ole.close()
    raise RuntimeError(PASSWORD if encrypted else DAMAGED)


def _read(ole, stream):
    return ole.openstream(stream).read()


# ---- Word -----------------------------------------------------------------
def _pieces(word, table):
    """(first character, end character, file offset, bytes per character) for each piece of the text."""
    start, size = unpack_from("<II", word, 0x1A2)
    clx, pos = table[start:start + size], 0
    while clx[pos] == 1:  # formatting that comes before the piece table
        pos += 3 + unpack_from("<H", clx, pos + 1)[0]
    count = (unpack_from("<I", clx, pos + 1)[0] - 4) // 12
    positions = unpack_from(f"<{count + 1}I", clx, pos + 5)
    for i in range(count):
        offset = unpack_from("<I", clx, pos + 5 + 4 * (count + 1) + 8 * i + 2)[0]
        if offset & 0x40000000:  # one byte per character
            yield positions[i], positions[i + 1], (offset & 0x3FFFFFFF) // 2, 1
        else:
            yield positions[i], positions[i + 1], offset, 2


def _table_paragraphs(word, table):
    """File offsets just after each paragraph that (ends a table row, is inside a table)."""
    start, size = unpack_from("<II", word, 0x102)
    count = (size - 4) // 8
    row_ends, inside = set(), set()
    for page in unpack_from(f"<{count}I", table, start + 4 * (count + 1)) if count > 0 else ():
        base = (page & 0x3FFFFF) * 512
        runs = word[base + 511]
        for i in range(runs):
            at = base + 2 * word[base + 4 * (runs + 1) + 13 * i]
            if at == base:
                continue  # default formatting
            length = 2 * word[at] - 1 if word[at] else 2 * word[at + 1]
            at += 1 if word[at] else 2
            properties, end = word[at + 2:at + length], unpack_from("<I", word, base + 4 * (i + 1))[0]
            if b"\x17\x24\x01" in properties:  # sprmPFTtp = 1
                row_ends.add(end)
            if b"\x16\x24\x01" in properties:  # sprmPFInTable = 1
                inside.add(end)
    return row_ends, inside


def doc_blocks(path, separator):
    with _open(path, "WordDocument") as ole:
        word = _read(ole, "WordDocument")
        magic, version = unpack_from("<HH", word)
        flags = unpack_from("<H", word, 0x0A)[0]
        if flags & 0x100:
            raise RuntimeError(PASSWORD)
        if magic != 0xA5EC or version < 0xC1:
            raise RuntimeError("the file is from Word 95 or older; save it again as .docx")
        table = _read(ole, "1Table" if flags & 0x200 else "0Table")

    length = unpack_from("<I", word, 0x4C)[0]  # the main text, without headers and footnotes
    row_ends, inside = _table_paragraphs(word, table)
    text = []
    for first, last, offset, width in _pieces(word, table):
        last = min(last, length)
        if first >= last:
            break
        piece = word[offset:offset + (last - first) * width]
        # surrogatepass: one unit is one character here, so positions stay right for emoji
        chars = piece.decode("cp1252", "replace") if width == 1 else "".join(
            chr(unit) for unit in unpack_from(f"<{len(piece) // 2}H", piece))
        for i, char in enumerate(chars):
            if char == "\x07" and offset + (i + 1) * width in row_ends:
                char = "\x06"  # end of row, to tell it from the end of a cell
            elif char == "\r" and offset + (i + 1) * width in inside:
                char = "\n"  # a new paragraph in the same cell
            text.append(char)
    text = "".join(text).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore")

    # A field is \x13 instruction \x14 result \x15 (links, page numbers); keep the result only.
    field = re.compile("\x13[^\x13\x14\x15]*(?:\x14([^\x13\x14\x15]*))?\x15")
    while field.search(text):
        text = field.sub(lambda match: match.group(1) or "", text)
    text = text.translate({0x0B: "\n", 0x0C: "\r", 0x1E: "-", 0x1F: None, 0xA0: " ",
                           **dict.fromkeys((0x01, 0x02, 0x03, 0x04, 0x05, 0x08, 0x13, 0x14, 0x15))})
    for part in re.split("[\r\x06]", text):
        cells = [cell.strip() for cell in part.split("\x07")]
        yield separator.join(cell for cell in cells if cell)


# ---- PowerPoint -----------------------------------------------------------
_SLIDE_LIST, _SLIDE_REF, _TEXT_HEADER, _TEXT_16, _TEXT_8 = 4080, 1011, 3999, 4000, 4008
_OUTLINE_REF, _TEXTBOX = 3998, 0xF00D
_GROUP, _SHAPE, _POSITION, _PROPERTIES = 0xF003, 0xF004, 0xF00F, 0xF122


def _records(data, start, end):
    """(type, instance, is container, start, end) of each record."""
    while start + 8 <= end:
        version, kind, size = unpack_from("<HHI", data, start)
        yield kind, version >> 4, version & 15 == 15, start + 8, min(start + 8 + size, end)
        start += 8 + size


def _atom_text(data, kind, start, end):
    return data[start:end].decode("utf-16-le" if kind == _TEXT_16 else "latin-1", "ignore")


def _persist_offsets(data, edit):
    """Where the newest version of each object is. Returns (offsets by id, id of the document)."""
    offsets, document, seen = {}, None, set()
    while edit and edit not in seen:  # from the last save back to the first
        seen.add(edit)
        size = unpack_from("<I", data, edit + 4)[0]
        previous, directory, document_id = unpack_from("<III", data, edit + 16)
        if size >= 32 and unpack_from("<I", data, edit + 36)[0]:
            raise RuntimeError(PASSWORD)
        document = document or document_id
        at, end = directory + 8, directory + 8 + unpack_from("<I", data, directory + 4)[0]
        while at < end:
            entry = unpack_from("<I", data, at)[0]
            first, count = entry & 0xFFFFF, entry >> 20
            for i, offset in enumerate(unpack_from(f"<{count}I", data, at + 4)):
                offsets.setdefault(first + i, offset)
            at += 4 + 4 * count
        edit = previous
    return offsets, document


def _is_table(data, start, end):
    """A table is a group whose first shape has the property tableProperties (0x39F)."""
    for kind, _, _, at, stop in _records(data, start, end):
        return kind == _SHAPE and any(
            unpack_from("<H", data, prop)[0] & 0x3FFF == 0x39F
            for kind, count, _, first, _ in _records(data, at, stop) if kind == _PROPERTIES
            for prop in range(first, first + 6 * count, 6))
    return False


def _table_rows(data, start, end, outline, separator):
    """The cells of a table are separate shapes: put those at the same height in one row."""
    rows = {}
    for kind, _, _, at, stop in _records(data, start, end):
        position = next((r[3] for r in _records(data, at, stop) if r[0] == _POSITION), None)
        text = " ".join(_slide_texts(data, at, stop, outline, separator)).strip() if kind == _SHAPE else ""
        if text and position is not None:
            left, top = unpack_from("<ii", data, position)
            rows.setdefault(top, []).append((left, text.replace("\r", "\v")))
    for _, cells in sorted(rows.items()):
        yield separator.join(text for _, text in sorted(cells))


def _slide_texts(data, start, end, outline, separator, in_textbox=False):
    """Text of the shapes of a slide, in order. Placeholders point to the text in the outline."""
    for kind, _, container, at, stop in _records(data, start, end):
        if kind == _TEXTBOX:
            yield from _slide_texts(data, at, stop, outline, separator, True)
        elif in_textbox and kind in (_TEXT_16, _TEXT_8):
            yield _atom_text(data, kind, at, stop)
        elif in_textbox and kind == _OUTLINE_REF:
            index = unpack_from("<I", data, at)[0]
            yield outline[index] if index < len(outline) else ""
        elif kind == _GROUP and _is_table(data, at, stop):
            yield from _table_rows(data, at, stop, outline, separator)
        elif container:
            yield from _slide_texts(data, at, stop, outline, separator)


def ppt_blocks(path, separator):
    with _open(path, "PowerPoint Document") as ole:
        data, user = _read(ole, "PowerPoint Document"), _read(ole, "Current User")
    token, edit = unpack_from("<II", user, 12)
    if token == 0xF3D1C4DF:
        raise RuntimeError(PASSWORD)
    offsets, document = _persist_offsets(data, edit)

    def children(offset):
        return _records(data, offset + 8, offset + 8 + unpack_from("<I", data, offset + 4)[0])

    slides = []  # (offset of the slide, its outline texts)
    for kind, instance, _, start, end in children(offsets[document]):
        if kind != _SLIDE_LIST or instance != 0:  # 1 and 2 are the masters and the notes
            continue
        for kind, _, _, at, stop in _records(data, start, end):
            if kind == _SLIDE_REF:
                slides.append((offsets[unpack_from("<I", data, at)[0]], []))
            elif kind == _TEXT_HEADER and slides:
                slides[-1][1].append("")
            elif kind in (_TEXT_16, _TEXT_8) and slides and slides[-1][1]:
                slides[-1][1][-1] = _atom_text(data, kind, at, stop)
    for offset, outline in slides:
        end = offset + 8 + unpack_from("<I", data, offset + 4)[0]
        for text in _slide_texts(data, offset + 8, end, outline, separator):
            for paragraph in text.split("\r"):
                if paragraph.strip() != "*":  # "*" stands for the slide number or date
                    yield paragraph.replace("\v", "\n")


def old_office_blocks(path):
    """Paragraphs and table rows. A broken file gives one clear message instead of a technical one."""
    from caecus.processors.text_blocks import CELL_SEPARATOR
    reader = doc_blocks if str(path).lower().endswith(".doc") else ppt_blocks
    try:
        yield from reader(path, CELL_SEPARATOR)
    except (StructError, IndexError, KeyError, ValueError, OSError) as exc:
        raise RuntimeError(DAMAGED) from exc
