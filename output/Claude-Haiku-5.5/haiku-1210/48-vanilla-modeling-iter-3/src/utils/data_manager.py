"""Save and load mazes as .npy files with JSON sidecar metadata."""

import json
import os
from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator

META_SUFFIX = ".meta.json"


class DataManager:
    """Persists maze matrices to .npy files and restores them with metadata."""

    def __init__(self) -> None:
        self.save_path: Optional[str] = None
        self.load_path: Optional[str] = None
        self.file_size: int = 0
        self.validator = MazeValidator()

    @staticmethod
    def _metadata_path(npy_path: str) -> str:
        return npy_path[: -len(".npy")] + META_SUFFIX

    def save(self, maze_matrix: Any, save_path: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix and optional metadata.

        Returns dict with keys: success, save_path, file_size, metadata_path, error.
        """
        result: Dict[str, Any] = {
            "success": False,
            "save_path": None,
            "file_size": 0,
            "metadata_path": None,
            "error": None,
        }
        try:
            if not isinstance(save_path, str) or not save_path:
                raise ValueError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")
            errors = self.validator.check_format(maze_matrix)
            if errors:
                raise ValueError("invalid maze data: " + "; ".join(errors))

            path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze_matrix)

            meta: Dict[str, Any] = {
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "shape": [int(x) for x in maze_matrix.shape],
                "dtype": str(maze_matrix.dtype),
                "file_format": "npy",
            }
            if metadata:
                meta.update(metadata)
            meta_path = self._metadata_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            self.save_path = path
            self.file_size = os.path.getsize(path)
            result.update(
                {
                    "success": True,
                    "save_path": path,
                    "file_size": self.file_size,
                    "metadata_path": meta_path,
                }
            )
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def load(self, load_path: str) -> Dict[str, Any]:
        """Load a maze matrix and its metadata.

        Returns dict with keys: success, maze_matrix, metadata, error.
        Only structural integrity is enforced; connectivity is checked by
        the validator, so disconnected mazes still load.
        """
        result: Dict[str, Any] = {"success": False, "maze_matrix": None, "metadata": {}, "error": None}
        try:
            if not isinstance(load_path, str) or not load_path:
                raise ValueError("load_path must be a non-empty string")
            if not os.path.isfile(load_path):
                raise FileNotFoundError(f"file not found: {load_path}")
            if not load_path.lower().endswith(".npy"):
                raise ValueError("unsupported file format; expected a .npy file")
            try:
                matrix = np.load(load_path, allow_pickle=False)
            except Exception as exc:  # corrupted or non-npy content
                raise ValueError(f"file is corrupted or not a valid .npy file: {exc}") from exc

            notes: Dict[str, Any] = {}
            if isinstance(matrix, np.ndarray) and matrix.dtype != np.uint8 and (
                np.issubdtype(matrix.dtype, np.integer) or matrix.dtype == np.bool_
            ):
                if np.isin(matrix, (0, 1)).all():
                    notes["converted_from_dtype"] = str(matrix.dtype)
                    matrix = matrix.astype(np.uint8)

            errors = self.validator.check_format(matrix)
            if errors:
                raise ValueError("invalid maze data: " + "; ".join(errors))

            metadata = self._read_metadata(load_path)
            metadata.update(notes)
            metadata["shape"] = [int(x) for x in matrix.shape]
            metadata["dtype"] = str(matrix.dtype)
            metadata["file_size"] = os.path.getsize(load_path)

            self.load_path = load_path
            self.file_size = metadata["file_size"]
            result.update({"success": True, "maze_matrix": matrix, "metadata": metadata})
        except (OSError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def validate_file(self, load_path: str) -> Dict[str, Any]:
        """Load a file and run full validation (format, connectivity)."""
        loaded = self.load(load_path)
        if not loaded["success"]:
            return {"valid": False, "errors": [loaded["error"]], "maze_matrix": None, "metadata": {}}
        validation = self.validator.validate(loaded["maze_matrix"])
        return {
            "valid": validation["valid"],
            "errors": validation["errors"],
            "maze_matrix": loaded["maze_matrix"],
            "metadata": loaded["metadata"],
        }

    def _read_metadata(self, npy_path: str) -> Dict[str, Any]:
        meta_path = self._metadata_path(npy_path)
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}
