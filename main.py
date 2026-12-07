"""Caecus launcher. Run from the project root with: python main.py"""
import sys
from pathlib import Path

# Make the caecus package importable even when it is not pip-installed.
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from caecus.ui.app import main

if __name__ == "__main__":
    main()
