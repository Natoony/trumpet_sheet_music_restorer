import sys
from pathlib import Path

# The page reader and the instrument table sit next to the backend folder.
sys.path.insert(0, str(Path(__file__).parents[3]))

from score_builder import CannotRead  # noqa: E402,F401
