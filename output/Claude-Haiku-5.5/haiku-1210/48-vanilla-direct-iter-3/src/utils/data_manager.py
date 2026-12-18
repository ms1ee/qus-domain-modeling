"""Maze persistence: .npy storage with JSON metadata sidecar files."""

import datetime
import json
import os

import numpy as np

from maze_validator import MazeValidator


def _json_default(obj):
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


class DataManager:
    """Saves, loads and validates maze files."""

    @staticmethod
    def metadata_path_for(npy_path):
        """Return the metadata sidecar path for a .npy file."""
        return os.path.splitext(npy_path)[0] + ".meta.json"

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to a .npy file with optional metadata.

        Returns:
            dict with success, error, path, metadata_path, file_size_bytes,
            metadata_size_bytes.
        """
        result = {
            "success": False,
            "error": None,
            "path": None,
            "metadata_path": None,
            "file_size_bytes": 0,
            "metadata_size_bytes": 0,
        }
        try:
            if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
                raise ValueError("save_path must be a non-empty string")
            path = os.fspath(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")

            arr, errors, _ = MazeValidator().check_format(maze_matrix)
            if errors or arr is None:
                raise ValueError("cannot save invalid maze: " + "; ".join(errors or ["unknown"]))
            arr = arr.astype(np.uint8)

            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr)

            meta = {
                "shape": list(arr.shape),
                "dtype": "uint8",
                "open_cells": int(np.count_nonzero(arr == 0)),
                "wall_cells": int(np.count_nonzero(arr == 1)),
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "user_metadata": metadata or {},
            }
            meta = json.loads(json.dumps(meta, default=_json_default))
            meta_path = self.metadata_path_for(path)
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh, indent=2)

            result.update(
                {
                    "success": True,
                    "path": path,
                    "metadata_path": meta_path,
                    "file_size_bytes": os.path.getsize(path),
                    "metadata_size_bytes": os.path.getsize(meta_path),
                }
            )
        except ValueError as exc:
            result["error"] = str(exc)
        except OSError as exc:
            result["error"] = f"file system error while saving maze: {exc}"
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"unexpected error while saving maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load and format-check a maze stored as .npy.

        Connectivity is not enforced here; use validate_maze_file for that.

        Returns:
            dict with success, error, maze_matrix, metadata, file_size_bytes.
        """
        result = {
            "success": False,
            "error": None,
            "maze_matrix": None,
            "metadata": {},
            "file_size_bytes": 0,
        }
        try:
            if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
                raise ValueError("load_path must be a non-empty string")
            path = os.fspath(load_path)
            if not path.lower().endswith(".npy"):
                raise ValueError(f"unsupported file format for {path!r}: expected .npy")
            if not os.path.isfile(path):
                raise ValueError(f"file not found: {path!r}")
            size = os.path.getsize(path)
            if size == 0:
                raise ValueError(f"file is empty: {path!r}")
            result["file_size_bytes"] = size

            try:
                data = np.load(path, allow_pickle=False)
            except Exception as exc:  # noqa: BLE001
                raise ValueError(f"file is not a valid .npy file: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a numpy array")

            arr, errors, _ = MazeValidator().check_format(data)
            if errors or arr is None:
                raise ValueError("invalid maze data in file: " + "; ".join(errors or ["unknown"]))
            arr = arr.astype(np.uint8)

            metadata = self._read_metadata(path)
            if metadata is None:
                metadata = {
                    "shape": list(arr.shape),
                    "dtype": "uint8",
                    "open_cells": int(np.count_nonzero(arr == 0)),
                    "wall_cells": int(np.count_nonzero(arr == 1)),
                    "metadata_source": "derived",
                }
            else:
                metadata["metadata_source"] = "sidecar"
            result.update({"success": True, "maze_matrix": arr, "metadata": metadata})
        except ValueError as exc:
            result["error"] = str(exc)
        except OSError as exc:
            result["error"] = f"file system error while loading maze: {exc}"
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"unexpected error while loading maze: {exc}"
        return result

    def validate_maze_file(self, load_path, start_point=None, end_point=None):
        """Load a .npy maze and run the full validation on it.

        Returns:
            Validation dict (see MazeValidator.validate) with an extra
            key ``loaded`` (bool).
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {
                "valid": False,
                "errors": [loaded["error"]],
                "warnings": [],
                "error_message": loaded["error"],
                "loaded": False,
            }
        validation = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        validation["loaded"] = True
        return validation

    def _read_metadata(self, npy_path):
        meta_path = self.metadata_path_for(npy_path)
        if not os.path.isfile(meta_path):
            return None
        try:
            with open(meta_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None
