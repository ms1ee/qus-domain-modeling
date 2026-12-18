"""Save, load and validate maze data stored in numpy (.npy) files."""

import datetime
import os
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persist maze matrices together with metadata in .npy files."""

    NPY_SUFFIX = ".npy"

    def __init__(self) -> None:
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze and its metadata.

        The file contains a 0-d object array holding ``{"maze_matrix", "metadata"}``.
        Returns ``success``, ``error``, ``save_path``, ``file_size_bytes`` and ``metadata``.
        """
        try:
            if not isinstance(save_path, str) or not save_path.strip():
                raise ValueError("save_path must be a non-empty string")
            errors = self.validator.check_format(maze_matrix)
            if errors:
                raise ValueError("invalid maze matrix: " + "; ".join(errors))
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")

            path = save_path if save_path.endswith(self.NPY_SUFFIX) else save_path + self.NPY_SUFFIX
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            meta = self._build_metadata(maze_matrix)
            if metadata:
                meta.update(metadata)
            payload = np.empty((), dtype=object)
            payload[()] = {"maze_matrix": np.array(maze_matrix, copy=True), "metadata": meta}
            np.save(path, payload, allow_pickle=True)
            return {
                "success": True,
                "error": None,
                "save_path": path,
                "file_size_bytes": os.path.getsize(path),
                "metadata": meta,
            }
        except (OSError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "save_path": save_path,
                "file_size_bytes": 0,
                "metadata": None,
            }

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load a maze from a .npy file, validating its format and parsing metadata.

        Plain matrices (as saved by numpy directly) are accepted; their metadata is
        generated automatically. Matrices of 0/1 values with a non-uint8 integer
        dtype are converted to uint8.

        Returns ``success``, ``error``, ``maze_matrix``, ``metadata`` and ``load_status``.
        """
        try:
            if not isinstance(load_path, str):
                raise TypeError("load_path must be a string")
            if not os.path.isfile(load_path):
                raise FileNotFoundError(f"file not found: {load_path}")
            loaded = np.load(load_path, allow_pickle=True)
            if not isinstance(loaded, np.ndarray):
                raise ValueError("unsupported numpy file content (expected a single array)")

            stored_meta: Dict[str, Any] = {}
            if loaded.dtype == object and loaded.ndim == 0:
                payload = loaded.item()
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    raise ValueError("object payload does not contain a 'maze_matrix' entry")
                matrix = np.asarray(payload["maze_matrix"])
                stored_meta = dict(payload.get("metadata") or {})
            else:
                matrix = loaded

            if (
                matrix.dtype != np.uint8
                and matrix.dtype.kind in "biu"
                and matrix.size > 0
                and np.isin(matrix, (0, 1)).all()
            ):
                matrix = matrix.astype(np.uint8)

            errors = self.validator.check_format(matrix)
            if errors:
                raise ValueError("invalid maze file: " + "; ".join(errors))

            metadata = self._build_metadata(matrix)
            metadata.update(stored_meta)
            metadata["source_path"] = load_path
            return {
                "success": True,
                "error": None,
                "maze_matrix": matrix,
                "metadata": metadata,
                "load_status": "loaded",
            }
        except Exception as exc:  # noqa: BLE001 - any failure is reported, never raised
            return {
                "success": False,
                "error": f"{type(exc).__name__}: {exc}",
                "maze_matrix": None,
                "metadata": None,
                "load_status": "failed",
            }

    @staticmethod
    def _build_metadata(maze_matrix) -> Dict[str, Any]:
        matrix = np.asarray(maze_matrix)
        wall_count = int(np.count_nonzero(matrix == 1)) if matrix.size else 0
        return {
            "shape": [int(x) for x in matrix.shape],
            "dtype": str(matrix.dtype),
            "wall_count": wall_count,
            "path_count": int(matrix.size) - wall_count,
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
