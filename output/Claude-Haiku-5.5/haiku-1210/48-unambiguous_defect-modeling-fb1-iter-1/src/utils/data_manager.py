"""Saving and loading of maze data.

Mazes are stored as .npy arrays. Metadata is stored in a JSON sidecar file
named after the maze file with the suffix ``.meta.json``.
"""

import json
import os
import sys
import time
from typing import Any, Dict, Optional

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np  # noqa: E402

from algorithms.common import normalize_matrix  # noqa: E402
from config import MAZE_FILE_EXTENSION, METADATA_SUFFIX  # noqa: E402
from maze_validator import MazeValidator  # noqa: E402


def _to_jsonable(value: Any) -> Any:
    """Recursively convert values to JSON-serializable Python objects."""
    if isinstance(value, dict):
        return {str(key): _to_jsonable(val) for key, val in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _metadata_path(maze_path: str) -> str:
    base, _ = os.path.splitext(maze_path)
    return base + METADATA_SUFFIX


class DataManager:
    """Saves and loads maze matrices with validation and metadata."""

    def __init__(self, save_path: Optional[str] = None, load_path: Optional[str] = None):
        self.save_path = save_path
        self.load_path = load_path
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path: Optional[str] = None,
                  metadata: Optional[dict] = None) -> Dict[str, Any]:
        """Save a maze to a .npy file with an optional metadata sidecar.

        Returns:
            Dict with success, path, metadata_path and error.
        """
        result: Dict[str, Any] = {"success": False, "path": None,
                                  "metadata_path": None, "error": None}
        try:
            target = save_path or self.save_path
            if not target:
                raise ValueError("save_path is required")
            if not isinstance(target, str):
                raise TypeError("save_path must be a string")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict")
            if not target.lower().endswith(MAZE_FILE_EXTENSION):
                target += MAZE_FILE_EXTENSION

            maze = normalize_matrix(maze_matrix)
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            np.save(target, maze)

            sidecar = {
                "shape": list(maze.shape),
                "dtype": str(maze.dtype),
                "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "metadata": _to_jsonable(metadata or {}),
            }
            meta_path = _metadata_path(target)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(sidecar, handle, indent=2)

            result.update(success=True, path=target, metadata_path=meta_path)
        except Exception as exc:
            result["error"] = str(exc) or type(exc).__name__
        return result

    def load_maze(self, load_path: Optional[str] = None) -> Dict[str, Any]:
        """Load a maze from a .npy file and validate it.

        Structural problems make the load fail. Connectivity problems are
        reported in ``validation`` while the load itself still succeeds.

        Returns:
            Dict with success, maze_matrix, metadata, validation and error.
        """
        result: Dict[str, Any] = {"success": False, "maze_matrix": None,
                                  "metadata": {}, "validation": None, "error": None}
        try:
            path = load_path or self.load_path
            if not path:
                raise ValueError("load_path is required")
            if not isinstance(path, str):
                raise TypeError("load_path must be a string")
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if not path.lower().endswith(MAZE_FILE_EXTENSION):
                raise ValueError(f"unsupported file format for {path}; expected .npy")
            try:
                data = np.load(path, allow_pickle=False)
            except Exception as exc:
                raise ValueError(f"could not read maze file: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a single maze array")
            maze = normalize_matrix(data)

            metadata: Dict[str, Any] = {}
            meta_path = _metadata_path(path)
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        sidecar = json.load(handle)
                    user_meta = sidecar.get("metadata", {}) if isinstance(sidecar, dict) else {}
                    metadata = user_meta if isinstance(user_meta, dict) else {}
                except (json.JSONDecodeError, OSError):
                    metadata = {"warning": "metadata sidecar is unreadable and was ignored"}

            validation = self.validator.validate(
                maze, metadata.get("start_point"), metadata.get("end_point")
            )
            result.update(success=True, maze_matrix=maze, metadata=metadata,
                          validation=validation)
        except Exception as exc:
            result["error"] = str(exc) or type(exc).__name__
        return result
