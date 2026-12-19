"""Saving and loading maze matrices with JSON metadata sidecars."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import check_maze_matrix
from config import PATH, WALL


def _to_jsonable(value: Any) -> Any:
    """Recursively convert values into JSON-serialisable equivalents."""
    if isinstance(value, dict):
        return {str(k): _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


class DataManager:
    """Save and load maze matrices as .npy files with .json metadata."""

    def save_maze(self, maze_matrix: Any, save_path: Any,
                  metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix to a .npy file with a metadata sidecar.

        Args:
            maze_matrix: Maze matrix (numpy.ndarray with values 0/1).
            save_path: Destination path; '.npy' is appended if missing.
            metadata: Optional extra metadata dictionary.

        Returns:
            Dict with success, path, metadata_path and error.
        """
        result: Dict[str, Any] = {"success": False, "path": None,
                                  "metadata_path": None, "error": None}
        error = check_maze_matrix(maze_matrix)
        if error:
            result["error"] = error
            return result
        if save_path is None or not str(save_path).strip():
            result["error"] = "save_path must be a non-empty path"
            return result
        if metadata is not None and not isinstance(metadata, dict):
            result["error"] = "metadata must be a dictionary or None"
            return result

        path = Path(str(save_path))
        if path.suffix.lower() != ".npy":
            path = path.with_name(path.name + ".npy")

        maze = np.asarray(maze_matrix, dtype=np.uint8)
        info = {
            "shape": list(maze.shape),
            "dtype": "uint8",
            "wall_count": int(np.count_nonzero(maze == WALL)),
            "path_count": int(np.count_nonzero(maze == PATH)),
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        }
        full_meta = {**_to_jsonable(metadata or {}), **info}
        meta_path = path.with_suffix(".json")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze)
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(full_meta, fh, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"failed to save maze: {exc}"
            return result

        result.update(success=True, path=str(path), metadata_path=str(meta_path))
        return result

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load and validate a .npy maze file, auto-parsing metadata.

        Returns:
            Dict with success, maze_matrix, metadata and error.
        """
        result: Dict[str, Any] = {"success": False, "maze_matrix": None,
                                  "metadata": {}, "error": None}
        if load_path is None or not str(load_path).strip():
            result["error"] = "load_path must be a non-empty path"
            return result
        path = Path(str(load_path))
        if not path.exists():
            result["error"] = f"file not found: {path}"
            return result
        if not path.is_file():
            result["error"] = f"path is not a file: {path}"
            return result
        if path.suffix.lower() != ".npy":
            result["error"] = f"unsupported file format '{path.suffix}', expected .npy"
            return result
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["error"] = f"file is not a valid or intact .npy file: {exc}"
            return result
        if not isinstance(data, np.ndarray):
            result["error"] = "file does not contain a single array"
            return result
        error = check_maze_matrix(data)
        if error:
            result["error"] = f"invalid maze data: {error}"
            return result

        metadata: Dict[str, Any] = {
            "shape": list(data.shape),
            "dtype": str(data.dtype),
            "wall_count": int(np.count_nonzero(data == WALL)),
            "path_count": int(np.count_nonzero(data == PATH)),
        }
        sidecar = path.with_suffix(".json")
        if sidecar.is_file():
            try:
                with open(sidecar, "r", encoding="utf-8") as fh:
                    stored = json.load(fh)
                if isinstance(stored, dict):
                    metadata.update(stored)
            except (OSError, json.JSONDecodeError) as exc:
                metadata["metadata_warning"] = f"could not parse metadata file: {exc}"

        result.update(success=True, maze_matrix=data, metadata=metadata)
        return result
