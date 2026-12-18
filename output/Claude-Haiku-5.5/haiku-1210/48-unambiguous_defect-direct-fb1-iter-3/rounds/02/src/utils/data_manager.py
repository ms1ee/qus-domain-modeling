"""Saving and loading maze data in .npy and .json formats."""

import json
from pathlib import Path

import numpy as np

from maze_validator import MazeValidator

SUPPORTED_SUFFIXES = (".npy", ".json")


def _json_default(obj):
    """Convert numpy and other non-JSON types into serialisable values."""
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


def _load_failure(message):
    return {"success": False, "error": message, "maze_matrix": None, "metadata": {}}


def _save_failure(message):
    return {"success": False, "error": message, "save_path": None, "metadata_path": None}


class DataManager:
    """Persists maze matrices with optional metadata."""

    def __init__(self):
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze.

        .npy: the matrix is stored with np.save and metadata goes to a sidecar
        .json file with the same stem. .json: matrix and metadata are stored
        together in one JSON document. Suffix-less paths default to .npy.

        Returns dict: success, error, save_path, metadata_path, shape.
        """
        maze, errors = self._validator.check_format(maze_matrix)
        if errors:
            return _save_failure("; ".join(errors))
        if metadata is not None and not isinstance(metadata, dict):
            return _save_failure("metadata must be a dictionary or None")
        if not isinstance(save_path, (str, Path)) or not str(save_path).strip():
            return _save_failure("save_path must be a non-empty string or Path")

        path = Path(save_path)
        if path.suffix == "":
            path = path.with_suffix(".npy")
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            return _save_failure(
                f"unsupported save format {suffix!r}; use one of {SUPPORTED_SUFFIXES}"
            )

        meta = dict(metadata or {})
        meta.setdefault("shape", [int(maze.shape[0]), int(maze.shape[1])])
        meta_path = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if suffix == ".npy":
                with open(path, "wb") as handle:
                    np.save(handle, maze)
                meta_path = path.with_suffix(".json")
                meta_path.write_text(
                    json.dumps(meta, default=_json_default, indent=2), encoding="utf-8"
                )
            else:
                payload = {"maze_matrix": maze.tolist(), "metadata": meta}
                path.write_text(
                    json.dumps(payload, default=_json_default, indent=2), encoding="utf-8"
                )
        except (OSError, TypeError, ValueError) as exc:
            return _save_failure(f"failed to save maze: {exc}")

        return {
            "success": True,
            "error": None,
            "save_path": str(path),
            "metadata_path": str(meta_path) if meta_path is not None else None,
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
        }

    def load_maze(self, load_path):
        """Load a maze from a .npy or .json file and check its format.

        Returns dict: success, error, maze_matrix (uint8 ndarray or None),
        metadata (dict).
        """
        if not isinstance(load_path, (str, Path)) or not str(load_path).strip():
            return _load_failure("load_path must be a non-empty string or Path")
        path = Path(load_path)
        if not path.exists():
            return _load_failure(f"file not found: {path}")
        if not path.is_file():
            return _load_failure(f"path is not a file: {path}")

        suffix = path.suffix.lower()
        metadata = {}
        try:
            if suffix == ".npy":
                raw = np.load(path, allow_pickle=False)
                meta_path = path.with_suffix(".json")
                if meta_path.exists():
                    loaded_meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    if isinstance(loaded_meta, dict):
                        metadata = loaded_meta
            elif suffix == ".json":
                payload = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    return _load_failure("JSON file must contain a 'maze_matrix' key")
                raw = payload["maze_matrix"]
                loaded_meta = payload.get("metadata", {})
                metadata = loaded_meta if isinstance(loaded_meta, dict) else {}
            else:
                return _load_failure(
                    f"unsupported file format {suffix!r}; use one of {SUPPORTED_SUFFIXES}"
                )
        except (OSError, ValueError) as exc:
            return _load_failure(f"failed to read maze file: {exc}")

        maze, errors = self._validator.check_format(raw)
        if errors:
            return _load_failure("; ".join(errors))
        return {"success": True, "error": None, "maze_matrix": maze, "metadata": metadata}
