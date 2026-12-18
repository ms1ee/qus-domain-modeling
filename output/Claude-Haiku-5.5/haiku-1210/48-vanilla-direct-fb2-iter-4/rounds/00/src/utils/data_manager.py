"""Maze persistence: save / load numpy (.npy) files with JSON metadata."""

import json
import os

import numpy as np

from config import METADATA_SUFFIX


def _to_jsonable(value):
    """Recursively convert a value into JSON-serialisable Python objects."""
    if isinstance(value, dict):
        return {str(key): _to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _metadata_path(npy_path):
    """Return the JSON sidecar path that belongs to an .npy file."""
    return os.path.splitext(npy_path)[0] + METADATA_SUFFIX


class DataManager:
    """Save and load maze matrices with optional metadata."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to a .npy file with a JSON metadata sidecar.

        Args:
            maze_matrix: 2-D 0/1 numpy array.
            save_path: destination path; ".npy" is appended when missing.
            metadata: optional dict stored next to the matrix.

        Returns:
            dict with saved (bool), file_path, metadata_path,
            file_size_bytes (int) and error (None or message).
        """
        if not isinstance(maze_matrix, np.ndarray):
            return self._save_error("maze_matrix must be a numpy.ndarray")
        if maze_matrix.size == 0 or maze_matrix.ndim != 2:
            return self._save_error("maze_matrix must be a non-empty 2-D array")
        if maze_matrix.dtype.kind not in "biu" or not np.all(np.isin(maze_matrix, [0, 1])):
            return self._save_error("maze_matrix must contain only integer values 0 and 1")
        if save_path is None or str(save_path).strip() == "":
            return self._save_error("save_path must be a non-empty string")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_error("metadata must be a dict or None")

        path = str(save_path)
        if not path.lower().endswith(".npy"):
            path += ".npy"

        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze_matrix.astype(np.uint8))

            meta = _to_jsonable(dict(metadata)) if metadata else {}
            meta.update({"shape": list(maze_matrix.shape), "dtype": "uint8"})
            meta_path = _metadata_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2)
            size = os.path.getsize(path)
        except (OSError, TypeError, ValueError) as exc:
            return self._save_error(f"failed to save maze: {exc}")

        return {
            "saved": True,
            "file_path": path,
            "metadata_path": meta_path,
            "file_size_bytes": int(size),
            "error": None,
        }

    def load_maze(self, load_path):
        """Load and validate a maze stored in a .npy file.

        Args:
            load_path: path to a .npy file.

        Returns:
            dict with loaded (bool), maze_matrix (uint8 ndarray or None),
            metadata (dict, auto-parsed properties and sidecar contents),
            and error (None or message).
        """
        if load_path is None or str(load_path).strip() == "":
            return self._load_error("load_path must be a non-empty string")
        path = str(load_path)
        if not os.path.isfile(path):
            return self._load_error(f"file not found: {path}")
        if not path.lower().endswith(".npy"):
            return self._load_error("unsupported file format: expected a .npy file")

        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:
            return self._load_error(f"file is corrupted or not a valid .npy file: {exc}")

        if not isinstance(data, np.ndarray):
            return self._load_error("file does not contain a single numpy array")
        if data.size == 0 or data.ndim != 2:
            return self._load_error(
                f"invalid maze shape {data.shape}: expected a non-empty 2-D array"
            )
        if data.dtype.kind not in "biuf":
            return self._load_error(f"invalid data type {data.dtype}: expected numeric values")
        if not np.all(np.isin(data, [0, 1])):
            return self._load_error("invalid maze values: only 0 and 1 are allowed")

        maze = data.astype(np.uint8)
        metadata = {
            "shape": list(maze.shape),
            "rows": int(maze.shape[0]),
            "cols": int(maze.shape[1]),
            "dtype": "uint8",
            "file_size_bytes": int(os.path.getsize(path)),
            "has_metadata_file": False,
        }

        meta_path = _metadata_path(path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
                if isinstance(stored, dict):
                    metadata.update(stored)
                    metadata["has_metadata_file"] = True
                else:
                    metadata["metadata_warning"] = "metadata file does not contain a JSON object"
            except (OSError, json.JSONDecodeError) as exc:
                metadata["metadata_warning"] = f"could not read metadata file: {exc}"

        return {
            "loaded": True,
            "maze_matrix": maze,
            "metadata": metadata,
            "error": None,
        }

    @staticmethod
    def _save_error(message):
        return {
            "saved": False,
            "file_path": None,
            "metadata_path": None,
            "file_size_bytes": 0,
            "error": message,
        }

    @staticmethod
    def _load_error(message):
        return {
            "loaded": False,
            "maze_matrix": None,
            "metadata": {},
            "error": message,
        }
