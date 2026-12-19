"""Maze file storage: .npy matrices with .json metadata sidecars."""
from __future__ import annotations

import datetime
import json
import os

import numpy as np

from algorithms.common import check_maze_matrix
from config import Config
from maze_validator import MazeValidator

FORMAT_VERSION = 1


class DataManager:
    """Saves, loads and validates maze files.

    A maze is stored as <name>.npy. Metadata is stored next to it as
    <name>.json (same base name).

    Attributes:
        config: Config instance (uses "default_save_dir" for bare file names).
        save_path: last path used for saving.
        load_path: last path used for loading.
    """

    def __init__(self, config: Config = None) -> None:
        self.config = config if config is not None else Config()
        self.save_path = None
        self.load_path = None
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path: str, metadata: dict = None) -> dict:
        """Save a maze matrix to a .npy file with optional metadata.

        Returns:
            dict with keys success, path, metadata_path, error.
        """
        result = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            if not isinstance(save_path, str) or not save_path.strip():
                raise ValueError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dictionary or None")
            arr = check_maze_matrix(maze_matrix)
            if not np.isin(arr, [0, 1]).all():
                raise ValueError("maze matrix must contain only 0 (path) and 1 (wall) values")

            path = self._resolve_path(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            with open(path, "wb") as handle:
                np.save(handle, arr.astype(np.uint8))

            meta_path = self._sidecar_path(path)
            sidecar = {
                "format_version": FORMAT_VERSION,
                "shape": list(arr.shape),
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(sidecar, handle, indent=2, default=str)

            self.save_path = path
            result.update(success=True, path=path, metadata_path=meta_path)
        except ValueError as exc:
            result["error"] = str(exc)
        except OSError as exc:
            result["error"] = f"file system error while saving: {exc}"
        except Exception as exc:
            result["error"] = f"unexpected error while saving: {exc}"
        return result

    def load_maze(self, load_path: str) -> dict:
        """Load a maze from a .npy file and its optional metadata sidecar.

        Loading succeeds even when the maze is structurally valid but
        disconnected; the validation result reports such problems.

        Returns:
            dict with keys success, maze_matrix, metadata, validation, error.
        """
        result = {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "validation": None,
            "error": None,
        }
        try:
            if not isinstance(load_path, str) or not load_path.strip():
                raise ValueError("load_path must be a non-empty string")
            path = os.path.expanduser(load_path)
            if not os.path.isfile(path):
                raise ValueError(f"file not found: {path}")
            if not path.lower().endswith(".npy"):
                raise ValueError("maze files must have the .npy extension")

            try:
                arr = np.load(path, allow_pickle=False)
            except (ValueError, OSError) as exc:
                raise ValueError(f"could not read maze file: {exc}") from exc
            arr = check_maze_matrix(arr)

            meta_path = self._sidecar_path(path)
            metadata = {}
            if os.path.isfile(meta_path):
                with open(meta_path, "r", encoding="utf-8") as handle:
                    try:
                        metadata = json.load(handle)
                    except json.JSONDecodeError as exc:
                        raise ValueError(f"invalid metadata file: {exc}") from exc

            self.load_path = path
            result.update(
                success=True,
                maze_matrix=arr,
                metadata=metadata,
                validation=self._validator.validate(arr),
            )
        except ValueError as exc:
            result["error"] = str(exc)
        except OSError as exc:
            result["error"] = f"file system error while loading: {exc}"
        except Exception as exc:
            result["error"] = f"unexpected error while loading: {exc}"
        return result

    def validate_file(self, load_path: str, start_point=None, end_point=None) -> dict:
        """Load a maze file and validate it, including connectivity.

        Returns:
            dict with keys success, valid, error_messages, error.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {"success": False, "valid": False,
                    "error_messages": [loaded["error"]], "error": loaded["error"]}
        validation = self._validator.validate(loaded["maze_matrix"], start_point, end_point)
        return {"success": True, "valid": validation["valid"],
                "error_messages": validation["error_messages"], "error": None}

    def _resolve_path(self, save_path: str) -> str:
        path = os.path.expanduser(save_path)
        if os.path.dirname(path) == "":
            base = self.config.get("default_save_dir", "")
            if base:
                path = os.path.join(base, path)
        return path

    @staticmethod
    def _sidecar_path(path: str) -> str:
        return os.path.splitext(path)[0] + ".json"
