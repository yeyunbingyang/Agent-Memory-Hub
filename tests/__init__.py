import sys
from pathlib import Path

_backend = Path(__file__).resolve().parents[1] / "app" / "backend"
if _backend.is_dir() and str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))
