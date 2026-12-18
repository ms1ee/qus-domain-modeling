"""JSON persistence of the simulation snapshot."""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger(__name__)


def save_snapshot(path: str, data: Dict[str, Any]) -> None:
    """Write ``data`` as JSON to ``path`` atomically.

    The data is first written to a temporary file which then replaces the
    target, so a crash never leaves a half-written file behind.

    Args:
        path: Destination file path.
        data: JSON-serialisable dictionary.

    Raises:
        OSError: If the file cannot be written.
    """
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(temp_path, path)
    logger.info("Snapshot saved to %s", path)


def load_snapshot(path: str) -> Dict[str, Any]:
    """Load a JSON snapshot previously written by :func:`save_snapshot`.

    Args:
        path: Source file path.

    Returns:
        The decoded dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is not valid JSON.
    """
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
