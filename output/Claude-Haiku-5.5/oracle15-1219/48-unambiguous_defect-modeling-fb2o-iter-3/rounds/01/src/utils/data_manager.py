"""Saving and loading maze data (.npy matrices with .json metadata sidecars)."""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np

from algorithms.base import matrix_errors
from config import Config


class DataManager:
    """Stores and retrieves maze matrices.

    Each maze is stored as <name>.npy; its metadata is stored next to it as
    <name>.json.
    """

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config if config is not None else Config()
        self.default_save_path: str = str(self.config.get("default_save_path", "mazes"))
        self.file_format: str = ".npy"

    @staticmethod
    def _build_metadata(arr: np.ndarray, metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        meta: Dict[str, Any] = {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "generator_name": "unknown",
            "size": list(arr.shape),
            "extra": {},
        }
        if metadata:
            for key in ("created_at", "generator_name", "size"):
                if key in metadata:
                    meta[key] = metadata[key]
            extra = metadata.get("extra")
            if isinstance(extra, dict):
                meta["extra"].update(extra)
            for key, value in metadata.items():
                if key not in ("created_at", "generator_name", "size", "extra"):
                    meta["extra"][key] = value
        return meta

    def save_maze(self, maze_matrix, save_path: Optional[str] = None,
                  metadata: Optional[Dict[str, Any]] = None) -> dict:
        """Save a maze matrix and its metadata.

        Returns:
            dict with keys success, error, path, metadata_path, shape.
        """
        result: Dict[str, Any] = {
            "success": False, "error": None, "path": None, "metadata_path": None, "shape": None,
        }
        try:
            arr, errors = matrix_errors(maze_matrix)
            if errors or arr is None:
                raise ValueError("; ".join(errors))
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")
            if save_path is None:
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                save_path = os.path.join(self.default_save_path, f"maze_{stamp}{self.file_format}")
            if not isinstance(save_path, str) or not save_path:
                raise ValueError("save_path must be a non-empty string")
            path = save_path if save_path.lower().endswith(self.file_format) else save_path + self.file_format
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            np.save(path, arr)

            meta = self._build_metadata(arr, metadata)
            meta_path = os.path.splitext(path)[0] + ".json"
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh, indent=2, default=str)

            result.update({
                "success": True,
                "path": path,
                "metadata_path": meta_path,
                "shape": list(arr.shape),
            })
        except (ValueError, OSError, TypeError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path: str) -> dict:
        """Load a maze matrix and its metadata (if present).

        Returns:
            dict with keys success, error, maze_matrix, metadata, path.
        """
        result: Dict[str, Any] = {
            "success": False, "error": None, "maze_matrix": None, "metadata": {}, "path": None,
        }
        try:
            if not isinstance(load_path, str) or not load_path:
                raise ValueError("load_path must be a non-empty string")
            if not load_path.lower().endswith(self.file_format):
                raise ValueError(
                    f"unsupported file format for '{load_path}'; expected {self.file_format}"
                )
            if not os.path.isfile(load_path):
                raise ValueError(f"file not found: '{load_path}'")
            raw = np.load(load_path, allow_pickle=False)
            arr, errors = matrix_errors(raw)
            if errors or arr is None:
                raise ValueError("invalid maze file: " + "; ".join(errors))

            metadata: Dict[str, Any] = {}
            meta_path = os.path.splitext(load_path)[0] + ".json"
            if os.path.isfile(meta_path):
                with open(meta_path, "r", encoding="utf-8") as fh:
                    loaded = json.load(fh)
                if isinstance(loaded, dict):
                    metadata = loaded

            result.update({
                "success": True,
                "maze_matrix": arr,
                "metadata": metadata,
                "path": load_path,
            })
        except (ValueError, OSError) as exc:
            result["error"] = str(exc)
        return result
