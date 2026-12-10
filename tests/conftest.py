import sys
from pathlib import Path

# main.py imports the app modules as `ui.*`, so src/ has to be on sys.path for tests.
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
