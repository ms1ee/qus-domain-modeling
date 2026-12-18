"""Maze persistence: JSON and NumPy (.npy) saving and loading."""

import json
from pathlib import Path

import numpy as np

from algorithms._common import ensure_matrix
from config import JSON_INDENT

SUPPORTED_FORMATS = (".json", ".npy")


class DataManager:
    """Save and load maze matrices. Metadata is intentionally not persisted."""

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix to a .json or .npy file.

        Returns a dict with success, path, format, file_size_bytes and error.
        """
        if save_path is None or str(save_path).strip() == "":
            return self._save_error(save_path, "save path is empty")
        try:
            matrix = ensure_matrix(maze_matrix)
        except ValueError as exc:
            return self._save_error(save_path, str(exc))

        path = Path(save_path)
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_FORMATS:
            return self._save_error(
                save_path,
                f"unsupported save format {suffix!r}; use one of {SUPPORTED_FORMATS}",
            )
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if suffix == ".json":
                payload = {"maze_matrix": matrix.astype(int).tolist()}
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, indent=JSON_INDENT)
            else:
                np.save(path, matrix)
            size = path.stat().st_size
        except Exception as exc:  # noqa: BLE001 - report any I/O failure
            return self._save_error(save_path, f"failed to save maze: {exc}")

        return {
            "success": True,
            "path": str(path),
            "format": suffix[1:],
            "file_size_bytes": int(size),
            "file_size_kb": round(size / 1024.0, 3),
            "error": None,
        }

    def load_maze(self, load_path):
        """Load a maze matrix from a .npy (or .json) file.

        Returns a dict with success, maze_matrix (numpy.ndarray or None),
        path, format and error. Metadata is not loaded.
        """
        if load_path is None or str(load_path).strip() == "":
            return self._load_error(load_path, "load path is empty")
        path = Path(load_path)
        if not path.is_file():
            return self._load_error(load_path, f"file not found: {path}")
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_FORMATS:
            return self._load_error(
                load_path,
                f"unsupported file format {suffix!r}; use one of {SUPPORTED_FORMATS}",
            )
        try:
            if suffix == ".npy":
                matrix = np.load(path, allow_pickle=False)
            else:
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    return self._load_error(load_path, "JSON file has no 'maze_matrix' entry")
                matrix = np.asarray(payload["maze_matrix"])
        except Exception as exc:  # noqa: BLE001 - corrupted files must not crash
            return self._load_error(load_path, f"corrupted or invalid file: {exc}")

        problem = self._integrity_problem(matrix)
        if problem:
            return self._load_error(load_path, problem)

        return {
            "success": True,
            "maze_matrix": matrix,
            "path": str(path),
            "format": suffix[1:],
            "error": None,
        }

    @staticmethod
    def _integrity_problem(matrix):
        if not isinstance(matrix, np.ndarray):
            return "loaded object is not a numpy array"
        if matrix.dtype.kind not in ("b", "i", "u", "f"):
            return f"loaded array has non-numeric dtype {matrix.dtype}"
        if matrix.ndim != 2:
            return f"loaded array must be 2-D, got shape {matrix.shape}"
        if matrix.size == 0:
            return "loaded array is empty"
        return None

    @staticmethod
    def _save_error(save_path, message):
        return {
            "success": False,
            "path": None if save_path is None else str(save_path),
            "format": None,
            "file_size_bytes": 0,
            "file_size_kb": 0.0,
            "error": message,
        }

    @staticmethod
    def _load_error(load_path, message):
        return {
            "success": False,
            "maze_matrix": None,
            "path": None if load_path is None else str(load_path),
            "format": None,
            "error": message,
        }
