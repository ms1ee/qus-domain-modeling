"""Saving and loading mazes in numpy (.npy) format with metadata."""

from datetime import datetime
from pathlib import Path

import numpy as np

from algorithms.common import ensure_maze_array

FORMAT_VERSION = 1


def _to_builtin(value):
    """Recursively convert numpy values into built-in Python types."""
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (list, tuple)):
        return [_to_builtin(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _to_builtin(v) for k, v in value.items()}
    return value


class DataManager:
    """Saves and loads maze matrices with metadata as .npy files.

    The file stores a dictionary payload (format_version, maze_matrix,
    metadata) as a 0-d object array; plain .npy matrices can also be loaded.
    """

    def __init__(self, save_path=None, load_path=None):
        self.save_path = save_path
        self.load_path = load_path

    @staticmethod
    def _normalize_path(target):
        if not isinstance(target, (str, Path)):
            raise TypeError("file path must be a string or pathlib.Path")
        if str(target).strip() == "":
            raise ValueError("file path must not be empty")
        path = Path(target)
        if path.suffix.lower() != ".npy":
            path = Path(str(path) + ".npy")
        return path

    @staticmethod
    def _build_metadata(maze, metadata):
        meta = {
            "algorithm": None,
            "size": int(max(maze.shape)),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "start_point": None,
            "end_point": None,
        }
        if metadata is not None:
            if not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict")
            for key, value in metadata.items():
                meta[str(key)] = _to_builtin(value)
        return meta

    def save_maze(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze and its metadata to a .npy file.

        Returns:
            dict with save_status, file_size, save_path, error.
        """
        result = {"save_status": False, "file_size": 0, "save_path": None, "error": None}
        try:
            target = save_path if save_path is not None else self.save_path
            if target is None:
                raise ValueError("no save path given")
            path = self._normalize_path(target)
            maze = ensure_maze_array(maze_matrix)
            meta = self._build_metadata(maze, metadata)
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "format_version": FORMAT_VERSION,
                "maze_matrix": np.asarray(maze, dtype=np.uint8),
                "metadata": meta,
            }
            np.save(str(path), np.array(payload, dtype=object), allow_pickle=True)
            result.update(
                save_status=True,
                file_size=int(path.stat().st_size),
                save_path=str(path),
            )
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"save failed: {exc}"
        return result

    @staticmethod
    def _parse_payload(data):
        if isinstance(data, np.ndarray) and data.dtype == object and data.ndim == 0:
            payload = data.item()
            if isinstance(payload, dict) and "maze_matrix" in payload:
                return payload["maze_matrix"], dict(payload.get("metadata") or {})
            raise ValueError("file does not contain a valid maze payload")
        if isinstance(data, np.ndarray):
            size = int(max(data.shape)) if data.ndim > 0 else 0
            metadata = {
                "algorithm": None,
                "size": size,
                "created_at": None,
                "start_point": None,
                "end_point": None,
            }
            return data, metadata
        raise ValueError("unsupported .npy content")

    @staticmethod
    def _check_integrity(matrix):
        if not isinstance(matrix, np.ndarray):
            raise ValueError("loaded maze is not a numpy.ndarray")
        if matrix.size == 0:
            raise ValueError("loaded maze is empty")
        if matrix.ndim != 2:
            raise ValueError(f"loaded maze has incorrect shape {matrix.shape}")
        if not np.issubdtype(matrix.dtype, np.number):
            raise ValueError(f"loaded maze has non-numeric dtype {matrix.dtype}")
        if not np.isin(matrix, [0, 1]).all():
            raise ValueError("loaded maze contains values other than 0 and 1")

    def load_maze(self, load_path=None):
        """Load a maze and its metadata from a .npy file.

        Returns:
            dict with maze_matrix, metadata, load_status, error.
        """
        result = {"maze_matrix": None, "metadata": {}, "load_status": False, "error": None}
        try:
            target = load_path if load_path is not None else self.load_path
            if target is None:
                raise ValueError("no load path given")
            path = Path(target)
            if path.suffix.lower() != ".npy":
                raise ValueError(f"unsupported file format '{path.suffix}', expected .npy")
            if not path.is_file():
                raise FileNotFoundError(f"file not found: {path}")
            data = np.load(str(path), allow_pickle=True)
            matrix, metadata = self._parse_payload(data)
            self._check_integrity(matrix)
            result.update(maze_matrix=matrix, metadata=metadata, load_status=True)
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"load failed: {exc}"
        return result
