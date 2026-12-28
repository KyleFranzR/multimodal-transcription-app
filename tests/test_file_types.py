"""The file picker, the processors and the samples must agree on the supported file types."""
from pathlib import Path

import pytest

from caecus.processors.audio import AudioProcessor
from caecus.processors.document import DocumentProcessor
from caecus.processors.image import ImageProcessor
from caecus.ui.screens.attach import CATEGORIES

PROCESSORS = {"image": ImageProcessor, "document": DocumentProcessor, "audio": AudioProcessor, "video": AudioProcessor}


@pytest.mark.parametrize("kind, label, shown, types", CATEGORIES)
def test_picker_matches_processor(kind, label, shown, types):
    processor = PROCESSORS[kind](None) if PROCESSORS[kind] is AudioProcessor else PROCESSORS[kind]()
    offered = {pattern[1:].lower() for pattern in types[0][1].split()}
    assert offered <= processor.supported_extensions
    named = {ext.strip() for ext in shown.split(",")}
    assert named <= offered
    samples = {path.suffix for path in Path("storage/samples").iterdir()}
    assert named - {".bmp"} <= samples
