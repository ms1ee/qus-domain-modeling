"""Saving, loading and metadata handling for maze matrices in .npy format."""

import os
from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np

from config import PATH
from utils.grid import check_matrix

FORMAT_VERSION = 1


class DataManager:
    """Persists mazes as .npy files with optional metadata."""

    def save_maze(self, maze_matrix: Any, save_path: Any, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        result: Dict[str, Any] = {"success": False, "file_path": None, "file_size_bytes": 0, "error": None}
        try:
            error = check_matrix(maze_matrix)
            if error:
                raise ValueError(error)
            if save_path is None or not str(save_path).strip():
                raise ValueError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")
            path = str(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            matrix = np.asarray(maze_matrix).astype(np.uint8)
            payload = {
                "format_version": FORMAT_VERSION,
                "maze_matrix": matrix,
                "metadata": dict(metadata or {}),
                "shape": list(matrix.shape),
                "saved_at": datetime.now().isoformat(timespec="seconds"),
            }
            np.save(path, np.array(payload, dtype=object), allow_pickle=True)
            result.update(success=True, file_path=path, file_size_bytes=int(os.path.getsize(path)))
        except (ValueError, TypeError, OSError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        result: Dict[str, Any] = {"success": False, "maze_matrix": None, "metadata": {}, "error": None}
        try:
            if not load_path:
                raise ValueError("load_path must be a non-empty string")
            path = str(load_path)
            if not os.path.isfile(path):
                raise ValueError(f"file not found: {path}")
            if not path.lower().endswith(".npy"):
                raise ValueError("unsupported file format; expected .npy")
            try:
                data = np.load(path, allow_pickle=True)
            except Exception as exc:  # noqa: BLE001 - any read failure is a format/integrity error
                raise ValueError(f"file is corrupted or not a valid .npy file: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a numpy array")

            metadata: Dict[str, Any] = {}
            if data.dtype == object and data.ndim == 0:
                payload = data.item()
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    raise ValueError("object array does not contain a maze payload")
                matrix = np.asarray(payload["maze_matrix"])
                metadata = dict(payload.get("metadata") or {})
                metadata["format_version"] = payload.get("format_version")
                metadata["saved_at"] = payload.get("saved_at")
            else:
                matrix = data
                metadata["source"] = "raw_array"

            if matrix.size == 0:
                raise ValueError("loaded maze matrix is empty")
            if matrix.ndim != 2:
                raise ValueError(f"loaded maze must be 2-dimensional, got shape {matrix.shape}")
            if matrix.dtype.kind not in "biuf":
                raise ValueError(f"loaded maze has non-numeric dtype {matrix.dtype}")

            metadata.update({
                "shape": list(matrix.shape),
                "rows": int(matrix.shape[0]),
                "cols": int(matrix.shape[1]),
                "dtype": str(matrix.dtype),
                "unique_values": [v.item() if hasattr(v, "item") else v for v in np.unique(matrix)],
                "open_cells": int(np.count_nonzero(matrix == PATH)),
                "wall_cells": int(np.count_nonzero(matrix != PATH)),
            })
            result.update(success=True, maze_matrix=matrix, metadata=metadata)
        except (ValueError, TypeError, OSError) as exc:
            result["error"] = str(exc)
        return result
