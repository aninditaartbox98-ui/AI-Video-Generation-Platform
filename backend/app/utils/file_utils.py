"""
Utility helpers for file management.
"""

import uuid
from pathlib import Path


def generate_unique_id() -> str:
    """Return a short unique identifier (first 8 chars of a UUID4)."""
    return uuid.uuid4().hex[:8]


def resolve_background_image(assets_dir: Path, filename: str | None, default: str) -> Path:
    """
    Resolve the background image path.

    Tries *filename* first (if provided), then falls back to *default*.
    Raises FileNotFoundError if neither exists.
    """
    candidates = [filename, default] if filename else [default]

    for name in candidates:
        path = assets_dir / name
        if path.exists():
            return path

    raise FileNotFoundError(
        f"No background image found in '{assets_dir}'. "
        f"Add a PNG/JPG named '{default}' to the assets/ folder."
    )


def cleanup_file(path: Path) -> None:
    """Delete *path* silently (used to remove temp files)."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def cleanup_files(paths: list[Path]) -> None:
    """Delete every path in *paths* silently."""
    for p in paths:
        cleanup_file(p)
