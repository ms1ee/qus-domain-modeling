"""Small file-writing helpers shared by the output modules."""

from __future__ import annotations

from pathlib import Path


def write_text(path: str | Path, text: str) -> Path:
    """Write UTF-8 text to ``path``, creating parent directories if needed.

    Raises
    ------
    OSError
        If the file cannot be written.
    """
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if not text.endswith("\n"):
            text += "\n"
        target.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write {target}: {exc}") from exc
    return target
