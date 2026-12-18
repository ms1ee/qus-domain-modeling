"""Saving, loading and validating maze data (.npy and .json)."""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import normalize_maze
from config import Config
from maze_validator import MazeValidator

SUPPORTED_EXTENSIONS = (".npy", ".json")
_STANDARD_METADATA_KEYS = ("size", "created_at", "generation_algorithm", "custom_fields")


class DataManager:
    """Persists maze matrices with metadata.

    ``.npy`` files store the matrix; metadata goes to a sidecar
    ``<name>.meta.json`` file. ``.json`` files store both in one document.
    """

    def __init__(self, file_format: Optional[str] = None, config: Optional[Config] = None) -> None:
        cfg = config if config is not None else Config()
        self.file_format = (file_format or cfg.get("file_format", "npy")).lower().lstrip(".")
        self.save_path: Optional[str] = None
        self.load_path: Optional[str] = None

    @staticmethod
    def build_metadata(maze: np.ndarray, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Build a MazeMetadata-style dictionary."""
        source = dict(metadata or {})
        custom = dict(source.pop("custom_fields", {}) or {})
        for key in list(source.keys()):
            if key not in _STANDARD_METADATA_KEYS:
                custom[key] = source.pop(key)
        return {
            "size": source.get("size", list(maze.shape)),
            "created_at": source.get("created_at", datetime.now().isoformat()),
            "generation_algorithm": source.get("generation_algorithm", "unknown"),
            "custom_fields": custom,
        }

    def save_maze(self, maze_matrix, save_path: str,
                  metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze. Returns a dict with ``success``, ``path``, ``metadata_path``, ``error``."""
        result: Dict[str, Any] = {
            "success": False,
            "path": None,
            "metadata_path": None,
            "format": None,
            "error": None,
        }
        try:
            maze = normalize_maze(maze_matrix)
            if not isinstance(save_path, str) or not save_path:
                raise ValueError("save_path must be a non-empty string")
            extension = os.path.splitext(save_path)[1].lower()
            if extension not in SUPPORTED_EXTENSIONS:
                raise ValueError(
                    f"unsupported file extension {extension!r}; use .npy or .json"
                )
            meta = self.build_metadata(maze, metadata)
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)

            if extension == ".npy":
                with open(save_path, "wb") as handle:
                    np.save(handle, maze)
                meta_path = os.path.splitext(save_path)[0] + ".meta.json"
                with open(meta_path, "w", encoding="utf-8") as handle:
                    json.dump(meta, handle, indent=2, default=str)
                result["metadata_path"] = meta_path
            else:
                payload = {"maze_matrix": maze.tolist(), "metadata": meta}
                with open(save_path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, indent=2, default=str)

            self.save_path = save_path
            result.update({"success": True, "path": save_path, "format": extension[1:]})
        except (ValueError, TypeError, OSError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load a maze. Returns a dict with ``success``, ``maze_matrix``, ``metadata``, ``error``.

        Connectivity is not enforced here; use :meth:`validate_file` for that.
        """
        result: Dict[str, Any] = {
            "success": False,
            "maze_matrix": None,
            "metadata": None,
            "error": None,
        }
        try:
            if not isinstance(load_path, str) or not load_path:
                raise ValueError("load_path must be a non-empty string")
            if not os.path.isfile(load_path):
                raise ValueError(f"file not found: {load_path}")
            extension = os.path.splitext(load_path)[1].lower()
            metadata = None
            if extension == ".npy":
                try:
                    array = np.load(load_path, allow_pickle=False)
                except (ValueError, OSError) as exc:
                    raise ValueError(f"cannot read .npy file: {exc}") from exc
                meta_path = os.path.splitext(load_path)[0] + ".meta.json"
                if os.path.isfile(meta_path):
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        metadata = json.load(handle)
            elif extension == ".json":
                with open(load_path, "r", encoding="utf-8") as handle:
                    try:
                        data = json.load(handle)
                    except json.JSONDecodeError as exc:
                        raise ValueError(f"invalid JSON file: {exc}") from exc
                if not isinstance(data, dict) or "maze_matrix" not in data:
                    raise ValueError("JSON file must contain a 'maze_matrix' key")
                array = np.asarray(data["maze_matrix"])
                metadata = data.get("metadata")
            else:
                raise ValueError(f"unsupported file extension {extension!r}; use .npy or .json")

            maze = normalize_maze(array)
            self.load_path = load_path
            result.update({"success": True, "maze_matrix": maze, "metadata": metadata})
        except (ValueError, TypeError, OSError) as exc:
            result["error"] = str(exc)
        return result

    def validate_file(self, load_path: str,
                      start_point=None, end_point=None) -> Dict[str, Any]:
        """Load a file and run full maze validation on its contents."""
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {"valid": False, "errors": [loaded["error"]],
                    "error_messages": [loaded["error"]], "loaded": False}
        outcome = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        outcome["loaded"] = True
        return outcome
