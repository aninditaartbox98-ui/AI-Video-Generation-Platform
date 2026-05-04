"""
Root conftest — adds backend/ to sys.path so `from app.xxx import yyy` works
in all tests without installing the package.
"""
import sys
from pathlib import Path

# Ensure `backend/` is on the path
sys.path.insert(0, str(Path(__file__).parent))
