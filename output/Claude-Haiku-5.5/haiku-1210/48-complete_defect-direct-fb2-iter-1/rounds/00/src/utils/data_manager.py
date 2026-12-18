"""Saving and loading of maze matrices with JSON metadata sidecar files."""

import datetime
import json
import os
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices as .npy files with metadata in a .meta.json sidecar."""

    FORMAT_VERSION = "maze-npy-v1"

    def __init__(self) -> None:
        self._validator = MazeValidator()

    @staticmethod
    def metadata_path_for(npy_path: str) -> str:
        """Return the sidecar metadata path that belongs to ``npy_path``."""
        return os.path.splitext(npy_path)[0] + ".meta.json"

    def save_maze(self, maze_matrix: Any, save_path: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix and optional metadata.

        Args:
            maze_matrix: 2D matrix of 0/1 values.
            save_path: destination path; ".npy" is appended if missing.
            metadata: optional JSON-serializable dict.

        Returns:
            dict with success (bool), path, metadata_path, error (str or None).
        """
        result: Dict[str, Any] = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            if not isinstance(save_path, str) or not save_path.strip():
                raise ValueError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")
            report = self._validator.validate(maze_matrix)
            if not report["valid"]:
                raise ValueError("invalid maze matrix: " + report["error_message"])

            path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            maze = np.asarray(maze_matrix).astype(np.uint8)
            with open(path, "wb") as handle:
                np.save(handle, maze)

            meta: Dict[str, Any] = dict(metadata or {})
            meta.update({
                "shape": list(maze.shape),
                "dtype": "uint8",
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "format": self.FORMAT_VERSION,
            })
            meta_path = self.metadata_path_for(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            result.update({"success": True, "path": path, "metadata_path": meta_path})
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"save failed: {exc}"
        return result

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load and validate a .npy maze file and its metadata sidecar if present.

        Returns:
            dict with success (bool), maze_matrix (uint8 ndarray or None),
            metadata (dict), load_status (str), validation (dict or None),
            connected (bool), warnings (list), error (str or None).
        """
        result: Dict[str, Any] = {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "load_status": "failed",
            "validation": None,
            "connected": False,
            "warnings": [],
            "error": None,
        }
        if not isinstance(load_path, str) or not load_path.strip():
            result["error"] = "load_path must be a non-empty string"
            return result
        if not os.path.isfile(load_path):
            result["error"] = f"file not found: {load_path}"
            return result
        if not load_path.lower().endswith(".npy"):
            result["error"] = "unsupported file format: only .npy files can be loaded"
            return result
        try:
            data = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["error"] = f"file is corrupted or not a valid .npy file: {exc}"
            return result
        if not isinstance(data, np.ndarray):
            result["error"] = "file does not contain a single numpy array"
            return result

        report = self._validator.validate(data)
        result["validation"] = report
        result["connected"] = report["connected"]
        result["warnings"] = list(report["warnings"])
        if not report["valid"]:
            result["load_status"] = "invalid"
            result["error"] = "maze data failed validation: " + report["error_message"]
            return result

        metadata: Dict[str, Any] = {}
        meta_path = self.metadata_path_for(load_path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded_meta = json.load(handle)
                if isinstance(loaded_meta, dict):
                    metadata = loaded_meta
                else:
                    result["warnings"].append("metadata file does not contain a JSON object; ignored")
            except (OSError, json.JSONDecodeError) as exc:
                result["warnings"].append(f"metadata file could not be parsed: {exc}")

        result.update({
            "success": True,
            "maze_matrix": data.astype(np.uint8),
            "metadata": metadata,
            "load_status": "loaded",
        })
        return result
