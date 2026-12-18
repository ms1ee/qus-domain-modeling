"""Maze data persistence: .npy storage with a JSON metadata sidecar."""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator
from utils.grid import coerce_maze


def _json_default(obj: Any) -> Any:
    """Convert numpy and other non-JSON types into serializable values."""
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


class DataManager:
    """Saves and loads mazes as .npy files with optional JSON metadata."""

    def save_maze(self, maze_matrix: Any, save_path: Any,
                  metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze to a .npy file (adds the extension if missing).

        Metadata is written next to the maze as a .json file with the same base
        name.

        Returns:
            dict with keys: success (bool), path, metadata_path, error (str or None).
        """
        result: Dict[str, Any] = {
            "success": False,
            "path": None,
            "metadata_path": None,
            "error": None,
        }
        try:
            if not isinstance(save_path, (str, os.PathLike)) or not os.fspath(save_path).strip():
                raise TypeError("save_path must be a non-empty string or path")
            maze, err = coerce_maze(maze_matrix)
            if err is not None:
                raise ValueError(err)
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")

            path = os.fspath(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "wb") as handle:
                np.save(handle, maze)

            meta_path = os.path.splitext(path)[0] + ".json"
            payload = {
                "shape": list(maze.shape),
                "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, default=_json_default)

            result.update(success=True, path=path, metadata_path=meta_path)
        except Exception as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load a maze from a .npy file and its optional JSON metadata.

        Format checks are applied (numeric, 2-D, non-empty); connectivity is
        not enforced here (use `load_and_validate` for full validation).

        Returns:
            dict with keys: success (bool), maze_matrix (ndarray or None),
            metadata (dict), path, error (str or None).
        """
        result: Dict[str, Any] = {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "path": None,
            "error": None,
        }
        try:
            if not isinstance(load_path, (str, os.PathLike)):
                raise TypeError("load_path must be a string or path")
            path = os.fspath(load_path)
            if not os.path.isfile(path) and os.path.isfile(path + ".npy"):
                path += ".npy"
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if not path.lower().endswith(".npy"):
                raise ValueError("unsupported file format; expected a .npy file")

            try:
                raw = np.load(path, allow_pickle=False)
            except (OSError, ValueError) as exc:
                raise ValueError(f"failed to read maze file {path}: {exc}") from exc
            maze, err = coerce_maze(raw)
            if err is not None:
                raise ValueError(f"invalid maze data in {path}: {err}")

            metadata: Dict[str, Any] = {}
            meta_path = os.path.splitext(path)[0] + ".json"
            if os.path.isfile(meta_path):
                with open(meta_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if isinstance(payload, dict):
                    stored = payload.get("metadata", payload)
                    metadata = stored if isinstance(stored, dict) else {}

            result.update(success=True, maze_matrix=maze, metadata=metadata, path=path)
        except Exception as exc:
            result["error"] = str(exc)
        return result

    def load_and_validate(self, load_path: Any, start_point: Any = None,
                          end_point: Any = None) -> Dict[str, Any]:
        """Load a maze and run full validation on it.

        Returns:
            dict with load status fields from load_maze plus 'validation'
            (the MazeValidator result, or None if loading failed).
        """
        loaded = self.load_maze(load_path)
        loaded["validation"] = None
        if not loaded["success"]:
            return loaded
        loaded["validation"] = MazeValidator().validate(
            loaded["maze_matrix"], start_point, end_point
        )
        return loaded
