"""Maze persistence: .npy matrices with JSON metadata sidecar files."""

import datetime
import json
import os
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import to_binary_array

METADATA_SUFFIX = ".meta.json"


class DataManager:
    """Saves and loads maze matrices together with their metadata."""

    def __init__(self, default_save_path: str = "data/mazes"):
        self.default_save_path = default_save_path

    def save_maze(
        self,
        maze_matrix: Any,
        save_path: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Save a maze to ``save_path`` (.npy) and its metadata to a .meta.json file.

        Returns:
            dict with keys: success, file_path, metadata_path, metadata, error.
        """
        try:
            grid = to_binary_array(maze_matrix)
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dictionary or None")
            if save_path is None:
                stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                save_path = os.path.join(self.default_save_path, f"maze_{stamp}.npy")
            if not isinstance(save_path, str) or not save_path.strip():
                raise ValueError("save_path must be a non-empty string")
            if not save_path.lower().endswith(".npy"):
                save_path += ".npy"

            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            np.save(save_path, grid, allow_pickle=False)

            meta: Dict[str, Any] = {
                "size": [int(grid.shape[0]), int(grid.shape[1])],
                "generation_algorithm": "unknown",
                "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            if metadata:
                meta.update(metadata)
            meta_path = save_path[:-4] + METADATA_SUFFIX
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except (TypeError, ValueError, OSError) as exc:
            return {
                "success": False,
                "file_path": None,
                "metadata_path": None,
                "metadata": None,
                "error": str(exc),
            }

        return {
            "success": True,
            "file_path": save_path,
            "metadata_path": meta_path,
            "metadata": meta,
            "error": None,
        }

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load a .npy maze, validate its format and integrity, and parse metadata.

        Returns:
            dict with keys: maze_matrix (numpy.ndarray or None),
            load_status ("success" or "failed"), metadata (dict or None), error.
        """
        result: Dict[str, Any] = {
            "maze_matrix": None,
            "load_status": "failed",
            "metadata": None,
            "error": None,
        }
        try:
            if not isinstance(load_path, str) or not load_path.strip():
                raise ValueError("load_path must be a non-empty string")
            if not os.path.isfile(load_path):
                raise FileNotFoundError(f"file not found: {load_path}")
            extension = os.path.splitext(load_path)[1].lower()
            if extension != ".npy":
                raise ValueError(f"unsupported file format '{extension}'; expected .npy")
            try:
                raw = np.load(load_path, allow_pickle=False)
            except (OSError, ValueError, EOFError) as exc:
                raise ValueError(f"file is corrupted or not a valid numpy file: {exc}") from exc
            grid = to_binary_array(raw)
            metadata = self._read_metadata(load_path, grid)
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
            return result

        result["maze_matrix"] = grid
        result["load_status"] = "success"
        result["metadata"] = metadata
        return result

    @staticmethod
    def _read_metadata(load_path: str, grid: np.ndarray) -> Dict[str, Any]:
        """Read the sidecar metadata, or derive basic metadata automatically."""
        meta_path = os.path.splitext(load_path)[0] + METADATA_SUFFIX
        metadata: Dict[str, Any] = {}
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata.update(loaded)
            except (OSError, json.JSONDecodeError):
                pass
        metadata.setdefault("size", [int(grid.shape[0]), int(grid.shape[1])])
        metadata.setdefault("generation_algorithm", "unknown")
        metadata.setdefault(
            "created_at",
            datetime.datetime.fromtimestamp(os.path.getmtime(load_path)).isoformat(timespec="seconds"),
        )
        metadata["file_format"] = "npy"
        metadata["source_file"] = load_path
        return metadata
