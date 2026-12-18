"""Save, load and manage maze data (.npy matrices with .json metadata sidecars)."""

from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import check_maze_matrix
from config import DEFAULT_SAVE_FORMAT, MAZE_EXTENSION, METADATA_EXTENSION


def _to_builtin(value: Any) -> Any:
    """Convert values into JSON-serialisable Python built-ins."""
    if isinstance(value, dict):
        return {str(k): _to_builtin(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_builtin(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


class MazeDataManager:
    """Persist and restore maze matrices together with metadata."""

    def __init__(self, default_save_format: str = DEFAULT_SAVE_FORMAT) -> None:
        if default_save_format != "npy":
            raise ValueError(f"unsupported save format {default_save_format!r}; only 'npy' is supported")
        self.default_save_format = default_save_format

    def save_maze(
        self,
        maze_matrix: Any,
        save_path: Any,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Save a maze to ``save_path`` (.npy added if missing) with a .json metadata file."""
        try:
            errors = check_maze_matrix(maze_matrix)
            if errors:
                raise ValueError("cannot save invalid maze: " + "; ".join(errors))
            if save_path is None:
                raise ValueError("save_path must not be None")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dictionary or None")

            path = Path(str(save_path))
            if path.suffix.lower() != MAZE_EXTENSION:
                path = Path(str(path) + MAZE_EXTENSION)
            maze = np.asarray(maze_matrix).astype(np.uint8)

            full_meta: Dict[str, Any] = {
                "format_version": 1,
                "shape": list(maze.shape),
                "saved_at": _dt.datetime.now().isoformat(timespec="seconds"),
            }
            full_meta.update(_to_builtin(metadata or {}))

            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
            meta_path = path.with_suffix(METADATA_EXTENSION)
            meta_path.write_text(json.dumps(full_meta, indent=2), encoding="utf-8")
            return {
                "saved": True,
                "save_path": str(path),
                "metadata_path": str(meta_path),
                "error": None,
            }
        except (OSError, ValueError, TypeError) as exc:
            return {"saved": False, "save_path": None, "metadata_path": None, "error": str(exc)}

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load a maze matrix and its metadata.

        Returns dict with keys maze_matrix, metadata, loaded, error.
        Structural format checks are applied; connectivity is left to MazeValidator.
        """
        try:
            if load_path is None:
                raise ValueError("load_path must not be None")
            path = Path(str(load_path))
            if not path.exists():
                raise FileNotFoundError(f"file not found: {path}")
            if path.suffix.lower() != MAZE_EXTENSION:
                raise ValueError(f"unsupported file format {path.suffix!r}; expected {MAZE_EXTENSION}")
            maze = np.load(path, allow_pickle=False)
            errors = check_maze_matrix(maze)
            if errors:
                raise ValueError("invalid maze file: " + "; ".join(errors))
            maze = maze.astype(np.uint8)

            metadata: Dict[str, Any] = {}
            meta_path = path.with_suffix(METADATA_EXTENSION)
            if meta_path.exists():
                loaded_meta = json.loads(meta_path.read_text(encoding="utf-8"))
                if not isinstance(loaded_meta, dict):
                    raise ValueError("metadata file must contain a JSON object")
                metadata = loaded_meta
            return {"maze_matrix": maze, "metadata": metadata, "loaded": True, "error": None}
        except (OSError, ValueError, TypeError, EOFError) as exc:
            return {"maze_matrix": None, "metadata": {}, "loaded": False, "error": str(exc)}
