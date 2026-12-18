"""Maze data persistence in .npy and .json formats."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

import numpy as np

SUPPORTED_EXTENSIONS = (".npy", ".json")


def _file_size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


class DataManager:
    """Save and load maze matrices. Metadata is not stored or restored."""

    def __init__(
        self,
        save_path: Optional[str] = None,
        load_path: Optional[str] = None,
        file_format: str = "npy",
    ) -> None:
        self.save_path = save_path
        self.load_path = load_path
        self.file_format = file_format

    def save_maze(self, maze_matrix, save_path: Optional[str] = None) -> Dict[str, Any]:
        """Save a maze matrix to a .json or .npy file.

        Returns:
            dict with saved (bool), path, file_size_bytes and error.
        """
        path = save_path or self.save_path
        result: Dict[str, Any] = {
            "saved": False,
            "path": path,
            "file_size_bytes": 0,
            "error": None,
        }
        if not isinstance(maze_matrix, np.ndarray):
            result["error"] = "maze_matrix must be a numpy.ndarray"
            return result
        if not isinstance(path, str) or not path:
            result["error"] = "save_path must be a non-empty string"
            return result
        extension = os.path.splitext(path)[1].lower()
        if extension not in SUPPORTED_EXTENSIONS:
            result["error"] = f"unsupported save format '{extension}'; use .json or .npy"
            return result

        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if extension == ".json":
                payload = {"dtype": str(maze_matrix.dtype), "maze_matrix": maze_matrix.tolist()}
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)
            else:
                np.save(path, maze_matrix, allow_pickle=False)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"failed to save maze: {exc}"
            return result

        result["saved"] = True
        result["file_size_bytes"] = _file_size(path)
        return result

    def load_maze(self, load_path: Optional[str] = None) -> Dict[str, Any]:
        """Load a maze by file extension (.npy or .json)."""
        path = load_path or self.load_path
        if not isinstance(path, str) or not path:
            return {"maze_matrix": None, "loaded": False, "error": "load_path must be a non-empty string"}
        extension = os.path.splitext(path)[1].lower()
        if extension == ".npy":
            return self.load_npy(path)
        if extension == ".json":
            return self.load_json(path)
        return {
            "maze_matrix": None,
            "loaded": False,
            "error": f"unsupported load format '{extension}'; use .npy or .json",
        }

    def load_npy(self, load_path: str) -> Dict[str, Any]:
        """Load and validate a .npy maze file (format and integrity only)."""
        result: Dict[str, Any] = {"maze_matrix": None, "loaded": False, "error": None}
        if not os.path.isfile(load_path):
            result["error"] = f"file not found: {load_path}"
            return result
        if os.path.splitext(load_path)[1].lower() != ".npy":
            result["error"] = "file must have a .npy extension"
            return result
        try:
            array = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["error"] = f"invalid or corrupted .npy file: {exc}"
            return result
        return self._finish_load(array, result)

    def load_json(self, load_path: str) -> Dict[str, Any]:
        """Load a maze saved by save_maze in .json format."""
        result: Dict[str, Any] = {"maze_matrix": None, "loaded": False, "error": None}
        if not os.path.isfile(load_path):
            result["error"] = f"file not found: {load_path}"
            return result
        try:
            with open(load_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            result["error"] = f"invalid or corrupted .json file: {exc}"
            return result
        if not isinstance(payload, dict) or "maze_matrix" not in payload:
            result["error"] = "json file must contain a 'maze_matrix' entry"
            return result
        try:
            array = np.array(payload["maze_matrix"])
        except (ValueError, TypeError) as exc:
            result["error"] = f"maze_matrix could not be converted to an array: {exc}"
            return result
        return self._finish_load(array, result)

    @staticmethod
    def _finish_load(array: Any, result: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(array, np.ndarray):
            result["error"] = "file does not contain a numpy array"
        elif array.size == 0:
            result["error"] = "maze matrix is empty"
        elif array.ndim != 2:
            result["error"] = f"maze matrix must be 2-dimensional, got shape {array.shape}"
        elif array.dtype.kind not in "biuf":
            result["error"] = f"maze matrix has non-numeric dtype {array.dtype}"
        else:
            result["maze_matrix"] = array
            result["loaded"] = True
        return result
