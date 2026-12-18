"""Maze persistence in numpy (.npy) format with metadata support.

Files are stored as a 0-d object array holding a dictionary with the
maze matrix, metadata and a format version. Plain numeric .npy arrays
(for example raw maze dumps) are also accepted when loading.
"""

import os

import numpy as np

from algorithms.common import ensure_maze_array
from config import MAZE_FILE_EXTENSION
from maze_validator import MazeValidator

PAYLOAD_FORMAT = "maze_npy"
PAYLOAD_VERSION = 1


def _format_size(num_bytes):
    size = float(num_bytes)
    for unit in ("B", "KB", "MB"):
        if size < 1024:
            return f"{int(size)} B" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024
    return f"{size:.2f} GB"


class DataManager:
    """Save, load and validate maze data files."""

    def __init__(self, validator=None):
        self.validator = validator if validator is not None else MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze and optional metadata to a .npy file.

        Args:
            maze_matrix: 2D matrix with values 0 and 1.
            save_path: Destination path; '.npy' is appended if missing.
            metadata: Optional dictionary of picklable metadata.

        Returns:
            dict: success, save_status, file_path, file_size_bytes, file_size, error.
        """
        try:
            if save_path is None or not str(save_path).strip():
                raise ValueError("save path must be a non-empty string")
            maze = ensure_maze_array(maze_matrix)
            if metadata is None:
                meta = {}
            elif isinstance(metadata, dict):
                meta = dict(metadata)
            else:
                raise ValueError("metadata must be a dictionary or None")
            meta["shape"] = list(maze.shape)

            path = os.fspath(save_path)
            if not path.lower().endswith(MAZE_FILE_EXTENSION):
                path += MAZE_FILE_EXTENSION
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            payload = np.empty((), dtype=object)
            payload[()] = {
                "format": PAYLOAD_FORMAT,
                "version": PAYLOAD_VERSION,
                "maze_matrix": maze,
                "metadata": meta,
            }
            np.save(path, payload, allow_pickle=True)
            size_bytes = os.path.getsize(path)
            return {
                "success": True,
                "save_status": "saved",
                "file_path": path,
                "file_size_bytes": size_bytes,
                "file_size": _format_size(size_bytes),
                "error": None,
            }
        except (ValueError, TypeError, OSError) as exc:
            return {
                "success": False,
                "save_status": "failed",
                "file_path": None,
                "file_size_bytes": 0,
                "file_size": _format_size(0),
                "error": str(exc),
            }

    def load_maze(self, load_path):
        """Load a maze and its metadata from a .npy file.

        Returns:
            dict: success, load_status, maze_matrix, metadata, file_path, error.
            Integrity problems (unreadable file, non-numeric or wrong-shape data)
            produce success=False. Value/connectivity problems are left for
            validate() so they can be reported precisely.
        """
        result = {
            "success": False,
            "load_status": "failed",
            "maze_matrix": None,
            "metadata": {},
            "file_path": None,
            "error": None,
        }
        try:
            if load_path is None or not str(load_path).strip():
                raise ValueError("load path must be a non-empty string")
            path = os.fspath(load_path)
            result["file_path"] = path
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if not path.lower().endswith(MAZE_FILE_EXTENSION):
                raise ValueError(f"unsupported file format for '{path}'; expected .npy")
            try:
                raw = np.load(path, allow_pickle=True)
            except Exception as exc:
                raise ValueError(f"file is not a readable numpy file or is corrupted: {exc}") from exc

            matrix, metadata = self._parse_payload(raw)
            arr = np.asarray(matrix)
            if arr.size == 0:
                raise ValueError("loaded maze matrix is empty")
            if arr.ndim != 2:
                raise ValueError(f"loaded maze matrix must be 2-dimensional, got shape {arr.shape}")
            if arr.dtype.kind not in "biuf":
                raise ValueError(f"loaded maze matrix has a non-numeric data type {arr.dtype}")
            if np.isin(arr, (0, 1)).all():
                arr = arr.astype(np.uint8)
            result.update(
                success=True,
                load_status="loaded",
                maze_matrix=arr,
                metadata=metadata,
            )
        except (ValueError, OSError) as exc:
            result["error"] = str(exc)
        return result

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze file and run full validation on its contents."""
        result = self.load_maze(load_path)
        if not result["success"]:
            result["valid"] = False
            result["validation"] = None
            return result
        validation = self.validator.validate(result["maze_matrix"], start_point, end_point)
        result["validation"] = validation
        result["valid"] = validation["valid"]
        return result

    @staticmethod
    def _parse_payload(raw):
        if isinstance(raw, np.ndarray) and raw.dtype == object and raw.shape == ():
            payload = raw.item()
            if isinstance(payload, dict) and "maze_matrix" in payload:
                metadata = payload.get("metadata") or {}
                if not isinstance(metadata, dict):
                    raise ValueError("metadata stored in the file is corrupted")
                return payload["maze_matrix"], metadata
            raise ValueError("unrecognised object payload in .npy file")
        if isinstance(raw, np.ndarray):
            return raw, {}
        raise ValueError("file does not contain a numpy array")
