"""Saving and loading of maze matrices with JSON metadata sidecars."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np

from maze_validator import MazeValidator

NPY_SUFFIX = ".npy"
META_SUFFIX = ".meta.json"


class DataManager:
    """Manages persistence of maze data in .npy format.

    Relative save paths are resolved against ``base_directory``. Relative
    load paths are first resolved against the current working directory and,
    if no file exists there, against ``base_directory``. Metadata is stored
    next to the matrix in ``<name>.meta.json``.
    """

    def __init__(self, base_directory: str = "data") -> None:
        self.base_directory = os.fspath(base_directory)
        self.validator = MazeValidator(strict_mode=False)

    def _resolve_save(self, path) -> Path:
        candidate = Path(os.fspath(path))
        if not candidate.is_absolute():
            candidate = Path(self.base_directory) / candidate
        return candidate

    def _resolve_load(self, path) -> Path:
        candidate = Path(os.fspath(path))
        if candidate.is_absolute():
            return candidate
        if candidate.exists():
            return candidate
        return Path(self.base_directory) / candidate

    def save_maze(self, maze_matrix, save_path, metadata: Optional[dict] = None) -> dict:
        """Save a maze matrix and its metadata.

        Returns:
            dict with success, file_path, metadata_path and error_message.
        """
        try:
            if not isinstance(save_path, (str, os.PathLike)) or not os.fspath(save_path).strip():
                raise ValueError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")
            validation = self.validator.validate(maze_matrix)
            if not validation["valid"]:
                raise ValueError("; ".join(validation["error_messages"]))

            maze = np.asarray(maze_matrix).astype(np.uint8)
            path = self._resolve_save(save_path)
            if path.suffix.lower() != NPY_SUFFIX:
                path = path.parent / (path.name + NPY_SUFFIX)
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze, allow_pickle=False)

            meta = {
                "shape": list(maze.shape),
                "dtype": str(maze.dtype),
                "file_format": "npy",
                "saved_at": datetime.now().isoformat(timespec="seconds"),
            }
            if metadata:
                meta.update(metadata)
            meta_path = path.parent / (path.name[: -len(NPY_SUFFIX)] + META_SUFFIX)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            return {
                "success": True,
                "file_path": str(path),
                "metadata_path": str(meta_path),
                "error_message": None,
            }
        except (OSError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "file_path": None,
                "metadata_path": None,
                "error_message": f"Failed to save maze: {exc}",
            }

    def load_maze(self, load_path) -> dict:
        """Load and validate a .npy maze file.

        Returns:
            dict with success, maze_matrix, load_status, metadata, warnings
            and error_message.
        """
        result = {
            "success": False,
            "maze_matrix": None,
            "load_status": "failed",
            "metadata": {},
            "warnings": [],
            "error_message": None,
        }
        try:
            if not isinstance(load_path, (str, os.PathLike)) or not os.fspath(load_path).strip():
                raise ValueError("load_path must be a non-empty string")
            path = self._resolve_load(load_path)
            if not path.exists():
                result["load_status"] = "file_not_found"
                result["error_message"] = f"File not found: {path}"
                return result
            if path.suffix.lower() != NPY_SUFFIX:
                result["load_status"] = "invalid_format"
                result["error_message"] = f"Unsupported file format '{path.suffix}'; expected .npy"
                return result
            try:
                data = np.load(path, allow_pickle=False)
            except (OSError, ValueError, EOFError) as exc:
                result["load_status"] = "corrupted"
                result["error_message"] = f"File is corrupted or unreadable: {exc}"
                return result
            if not isinstance(data, np.ndarray):
                result["load_status"] = "invalid_format"
                result["error_message"] = "File does not contain a single numpy array"
                return result

            validation = self.validator.validate(data)
            if not validation["valid"]:
                result["load_status"] = "invalid_data"
                result["error_message"] = "; ".join(validation["error_messages"])
                return result

            strict = MazeValidator(strict_mode=True).validate(data)
            warnings = list(result["warnings"])
            if not strict["valid"]:
                warnings.extend(strict["error_messages"])

            metadata = self._read_metadata(path)
            metadata.setdefault("shape", list(data.shape))
            metadata.setdefault("dtype", str(data.dtype))
            metadata.setdefault("file_format", "npy")

            result.update(
                {
                    "success": True,
                    "maze_matrix": data.astype(np.uint8),
                    "load_status": "loaded_with_warnings" if warnings else "loaded",
                    "metadata": metadata,
                    "warnings": warnings,
                }
            )
            return result
        except (OSError, TypeError, ValueError) as exc:
            result["load_status"] = "failed"
            result["error_message"] = f"Failed to load maze: {exc}"
            return result

    @staticmethod
    def _read_metadata(path: Path) -> dict:
        meta_path = path.parent / (path.name[: -len(NPY_SUFFIX)] + META_SUFFIX)
        if not meta_path.exists():
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}
