"""Grade 2 (contracted) braille for English and Filipino, using liblouis.

liblouis is a C library, called here through ctypes (it has no pip package).
It is looked up in caecus/bin/liblouis/ first, then in the system install.
Output is Unicode braille, with ordinary spaces and newlines.
"""
import ctypes
import re
from functools import lru_cache
from pathlib import Path

from caecus.config import IS_WINDOWS, PACKAGE_DIR

ENGLISH, FILIPINO, AUTO = "en", "fil", "auto"
TABLES = {
    ENGLISH: "en-ueb-g2.ctb",   # Unified English Braille, contracted
    FILIPINO: "fil-g2.ctb",     # Filipino Braille Code, contracted (liblouis 3.28+)
}
LANGUAGE_NAMES = {ENGLISH: "English", FILIPINO: "Filipino"}

# Common words used to tell the two languages apart. Words found in both
# ("at", "may", "a") are left out on purpose.
_MARKERS = {
    FILIPINO: frozenset(
        "ang ng mga sa na ay si ni nina sina kay ko mo niya namin natin ninyo nila ako ikaw ka "
        "siya kami tayo kayo sila ito iyan iyon dito diyan doon hindi po opo din rin lang lamang "
        "naman kung kapag dahil pero ngunit para wala mayroon meron isang aming ating kanyang "
        "kanilang akin iyo ano sino saan kailan bakit paano ba pa nga daw raw yung yan".split()),
    ENGLISH: frozenset(
        "the of and is are was were to in that it for with this you your have has had be been not "
        "on he she we they from as my his her their an or but if what which who when where how "
        "will would can could should there these those do does did".split()),
}
# Symbols the tables have no sign for.
_REPLACEMENTS = {"₱": "PHP ", "\t": " ", " ": " ", "­": "", "﻿": ""}

# BRF ("braille ready file") ASCII, listed in order of the dot pattern U+2800..U+283F.
_BRF = " A1B'K2L@CIF/MSP\"E3H9O6R^DJG>NTQ,*5<-U8V.%[$+X!&;:4\\0Z7(_?W]#Y)="


class BrailleError(Exception):
    """liblouis or one of its tables is missing or failed."""


@lru_cache(maxsize=None)
def _library():
    """Return (liblouis handle, tables directory)."""
    local = PACKAGE_DIR / "bin" / "liblouis"
    if IS_WINDOWS:
        candidates = [local / "bin" / "liblouis.dll"]
    else:
        candidates = [local / "lib" / "liblouis.so", "liblouis.so.20"]
    table_dirs = [local / "share" / "liblouis" / "tables",
                  Path("/usr/local/share/liblouis/tables"), Path("/usr/share/liblouis/tables")]

    for candidate in candidates:
        try:
            lib = ctypes.CDLL(str(candidate))
        except OSError:
            continue
        # A project-local library uses its own tables; a system one uses the system tables.
        is_local = Path(candidate).is_absolute()
        dirs = table_dirs[:1] if is_local else table_dirs[1:]
        tables = next((d for d in dirs if d.is_dir()), None)
        if tables is None:
            raise BrailleError("liblouis tables not found (see README: liblouis)")
        return lib, tables
    raise BrailleError("liblouis is not installed (see README: liblouis)")


def _liblouis_translate(text, language):
    lib, tables = _library()
    display, table = tables / "unicode.dis", tables / TABLES[language]
    if not table.is_file():
        raise BrailleError(f"{table.name} not found. {LANGUAGE_NAMES[language]} Grade 2 needs "
                           "a newer liblouis (see README: liblouis)")
    table_list = f"{display},{table}".encode()

    size = lib.lou_charSize()  # 2 or 4 bytes, depending on how liblouis was built
    encoding = "utf-32-le" if size == 4 else "utf-16-le"
    data = text.encode(encoding)
    length = len(data) // size
    capacity = length * 8 + 64
    in_len, out_len = ctypes.c_int(length), ctypes.c_int(capacity)
    out = ctypes.create_string_buffer(capacity * size)
    ok = lib.lou_translateString(table_list, data, ctypes.byref(in_len), out,
                                 ctypes.byref(out_len), None, None, 0)
    if not ok or in_len.value != length:
        raise BrailleError(f"liblouis could not translate with {table.name}")
    return out.raw[:out_len.value * size].decode(encoding).replace("⠀", " ")


def _is_six_dot(braille):
    return all(c == " " or "⠀" <= c <= "⠿" for c in braille)


def _unsupported_characters(text):
    """Characters liblouis would spell out as a hex escape (emoji and the like)."""
    return {c for c in set(text)
            if not c.isascii() and not c.isalpha()
            and not _is_six_dot(_liblouis_translate(c, ENGLISH))}


def _score(text):
    words = re.findall(r"[^\W\d_]+", text.lower())
    return {lang: sum(w in markers for w in words) for lang, markers in _MARKERS.items()}


def _pick(scores, fallback):
    if scores[FILIPINO] == scores[ENGLISH]:
        return fallback
    return max(scores, key=scores.get)


def detect_languages(lines):
    """One language per line.

    Lines are grouped into paragraphs (ended by a blank line or end punctuation), so that
    a sentence wrapped over several lines by OCR or a PDF keeps one language. A paragraph
    with no clear language takes the language of the whole text.
    """
    overall = _pick(_score("\n".join(lines)), ENGLISH)
    result, paragraph = [], []

    def close():
        if paragraph:
            result.extend([_pick(_score(" ".join(paragraph)), overall)] * len(paragraph))
            paragraph.clear()

    for line in lines:
        paragraph.append(line)
        if not line.strip() or line.rstrip().endswith((".", "!", "?", ":", '."', ".”")):
            close()
    close()
    return result


def translate(text, language=AUTO):
    """Translate to Grade 2 braille.

    Returns (braille, languages used, characters that were skipped). `language` is
    ENGLISH, FILIPINO or AUTO (decided per paragraph). Line breaks are kept.
    """
    for old, new in _REPLACEMENTS.items():
        text = text.replace(old, new)
    skipped = _unsupported_characters(text)
    for char in skipped:
        text = text.replace(char, " ")

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    languages = detect_languages(lines) if language == AUTO else [language] * len(lines)
    braille, used = [], set()
    for line, lang in zip(lines, languages):
        if line.strip():
            braille.append(_liblouis_translate(line, lang))
            used.add(lang)
        else:
            braille.append("")
    return "\n".join(braille), sorted(used), sorted(skipped)


def to_brf(pages):
    """BRF file contents for pages of Unicode braille lines (see embosser.paginate)."""
    def cell(char):
        if char == " ":
            return " "
        if not "⠀" <= char <= "⠿":
            raise BrailleError(f"{char!r} is not a six-dot braille cell, so it cannot go in a BRF file")
        return _BRF[ord(char) - 0x2800]

    return "\f".join("".join("".join(map(cell, line)) + "\r\n" for line in page) for page in pages)
