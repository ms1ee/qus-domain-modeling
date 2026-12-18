"""Saving and loading of maze matrices with JSON metadata sidecar files."""

import json
import os
from datetime import datetime

import numpy as np

from algorithms.common import check_maze_matrix
from config import DISCONNECTED_MAZE_FILE, EVALUATION_INPUT_DIR


def _json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    return str(value)


def _metadata_path(npy_path):
    return os.path.splitext(npy_path)[0] + ".json"


class DataManager:
    """Saves and loads maze data as .npy files with .json metadata."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to ``save_path`` (.npy added if missing).

        Metadata is written next to the matrix as a .json file with the same
        base name. Returns a dict with success, path, metadata_path, metadata,
        error.
        """
        error = check_maze_matrix(maze_matrix)
        if error is not None:
            return self._save_failure(error)
        if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
            return self._save_failure("save_path must be a non-empty string or path")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dict or None")

        path = os.fspath(save_path)
        if not path.lower().endswith(".npy"):
            path += ".npy"

        meta = dict(metadata or {})
        meta.update(
            {
                "shape": list(maze_matrix.shape),
                "dtype": "uint8",
                "format": "maze-npy-v1",
                "saved_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        meta_path = _metadata_path(path)
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, np.asarray(maze_matrix, dtype=np.uint8))
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)
        except (OSError, TypeError, ValueError) as exc:
            return self._save_failure(f"failed to save maze to {path}: {exc}")

        return {
            "success": True,
            "path": path,
            "metadata_path": meta_path,
            "metadata": meta,
            "error": None,
        }

    def load_maze(self, load_path):
        """Load and validate a .npy maze file.

        Returns a dict with success, maze_matrix, metadata, status and error.
        status is one of: loaded, invalid_path, file_not_found, invalid_format,
        corrupted, invalid_matrix.
        """
        if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
            return self._load_failure("invalid_path", "load_path must be a non-empty string or path")
        path = os.fspath(load_path)
        if not os.path.isfile(path):
            return self._load_failure("file_not_found", f"file not found: {path}")
        if not path.lower().endswith(".npy"):
            return self._load_failure(
                "invalid_format", f"unsupported file format for {path}; expected .npy"
            )
        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:  # any read failure means the file is unusable
            return self._load_failure("corrupted", f"could not read {path}: {exc}")
        if not isinstance(data, np.ndarray):
            return self._load_failure("invalid_format", f"{path} does not contain an array")

        error = check_maze_matrix(data)
        if error is not None:
            return self._load_failure("invalid_matrix", error)

        maze = data.astype(np.uint8)
        metadata = {
            "shape": list(maze.shape),
            "dtype": str(data.dtype),
            "wall_count": int(np.count_nonzero(maze == 1)),
            "open_count": int(np.count_nonzero(maze == 0)),
            "file_size_bytes": int(os.path.getsize(path)),
        }
        metadata.update(self._read_sidecar(path))
        return {
            "success": True,
            "maze_matrix": maze,
            "metadata": metadata,
            "status": "loaded",
            "error": None,
        }

    def load_evaluation_input(self, name=DISCONNECTED_MAZE_FILE):
        """Load a file from evaluation/inputs (e.g. disconnected_maze.npy)."""
        from config import PROJECT_ROOT  # local import keeps module header small

        if os.path.isabs(name):
            path = name
        else:
            path = os.path.join(EVALUATION_INPUT_DIR, name)
        if not os.path.exists(path) and PROJECT_ROOT:
            path = os.path.join(PROJECT_ROOT, "evaluation", "inputs", name)
        return self.load_maze(path)

    @staticmethod
    def _read_sidecar(npy_path):
        meta_path = _metadata_path(npy_path)
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"metadata_warning": f"could not parse {meta_path}: {exc}"}
        return data if isinstance(data, dict) else {"metadata_warning": "metadata is not a JSON object"}

    @staticmethod
    def _save_failure(message):
        return {
            "success": False,
            "path": None,
            "metadata_path": None,
            "metadata": {},
            "error": message,
        }

    @staticmethod
    def _load_failure(status, message):
        return {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "status": status,
            "error": message,
        }
