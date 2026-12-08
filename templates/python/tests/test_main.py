import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from main import greet  # noqa: E402


def test_greet():
    assert greet("World") == "Hello, World!"
