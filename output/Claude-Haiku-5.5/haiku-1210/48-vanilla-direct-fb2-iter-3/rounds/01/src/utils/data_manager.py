"""Save, load and validate mazes in numpy (.npy) format.

Metadata is stored in a JSON sidecar file next to the array
(``<name>.meta.json``) so that the array remains a plain .npy file.
"""

import json
import os
import time

import numpy as np

from maze_validator import MazeValidator, check_maze_format


class DataManager:
    """Persist and restore maze matrices with metadata."""

    SIDECAR_SUFFIX = ".meta.json"

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to ``save_path`` (``.npy`` appended if missing).

        Returns a dict with ``success``, ``error``, ``path``, ``metadata_path``
        and ``file_size_bytes``.
        """
        result = {
            "success": False,
            "error": None,
            "path": None,
            "metadata_path": None,
            "file_size_bytes": 0,
        }
        try:
            if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
                raise ValueError("save_path must be a non-empty string")
            errors = check_maze_format(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict")

            path = os.fspath(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            maze = np.asarray(maze_matrix, dtype=np.uint8)
            np.save(path, maze)

            meta = {
                "shape": list(maze.shape),
                "dtype": "uint8",
                "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            meta.update(metadata or {})
            meta_path = path[:-len(".npy")] + self.SIDECAR_SUFFIX
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            result.update(
                success=True,
                path=path,
                metadata_path=meta_path,
                file_size_bytes=os.path.getsize(path),
            )
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path):
        """Load a ``.npy`` maze and its metadata sidecar (if present).

        Integer or boolean arrays containing only 0 and 1 are converted to
        uint8 and the original dtype is recorded in the metadata.

        Returns a dict with ``success``, ``error``, ``maze_matrix``,
        ``metadata`` and ``file_size_bytes``.
        """
        result = {
            "success": False,
            "error": None,
            "maze_matrix": None,
            "metadata": {},
            "file_size_bytes": 0,
        }
        try:
            path = os.fspath(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if not path.lower().endswith(".npy"):
                raise ValueError("only .npy files are supported")
            try:
                data = np.load(path, allow_pickle=False)
            except Exception as exc:  # noqa: BLE001 - any parse failure is a format error
                raise ValueError(f"file is not a valid .npy file: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a numpy array")

            metadata = {}
            if data.dtype != np.uint8 and data.dtype.kind in "biu" and data.size:
                if np.isin(data, (0, 1)).all():
                    metadata["converted_from_dtype"] = str(data.dtype)
                    data = data.astype(np.uint8)

            errors = check_maze_format(data)
            if errors:
                raise ValueError("integrity check failed: " + "; ".join(errors))

            meta_path = path[:-len(".npy")] + self.SIDECAR_SUFFIX
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        loaded = json.load(handle)
                    if isinstance(loaded, dict):
                        metadata.update(loaded)
                except (OSError, ValueError):
                    metadata["metadata_error"] = "sidecar metadata could not be parsed"

            result.update(
                success=True,
                maze_matrix=data,
                metadata=metadata,
                file_size_bytes=os.path.getsize(path),
            )
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze file and run full validation (format, connectivity, reachability).

        Returns a dict combining the load result and validation result under
        ``load`` and ``validation`` keys, plus top-level ``valid`` and ``error``.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {"valid": False, "error": loaded["error"], "load": loaded, "validation": None}
        validation = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        return {
            "valid": validation["valid"],
            "error": validation["error_message"] or None,
            "load": loaded,
            "validation": validation,
        }
