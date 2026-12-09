"""MedClassify AI - Phase 2 FastAPI backend."""
import sys
from pathlib import Path

_root = str(Path(__file__).resolve().parent.parent)   # makes the bundled `medclassify` engine importable
if _root not in sys.path:
    sys.path.insert(0, _root)
