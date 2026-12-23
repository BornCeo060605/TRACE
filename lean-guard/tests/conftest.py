"""Puts src/ on the import path so tests can `import traceguard`, `import office`, ..."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
