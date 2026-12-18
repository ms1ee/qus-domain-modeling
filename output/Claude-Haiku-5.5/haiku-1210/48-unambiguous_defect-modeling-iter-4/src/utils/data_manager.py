"""Saving, loading and validating maze data (.npy matrices with .json metadata)."""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime

import numpy as np

from grid_utils import check_matrix
from maze_validator import MazeValidator


@dataclass
class MazeMetadata:
    """Descriptive information stored alongside a saved maze."""

    algorithm: str = "unknown"
    size: int = 0
    generation_time: float = 0.0
    created_at: str = ""

    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat(timespec="seconds")

    def to_dict(self):
        """Return the metadata as a dictionary."""
        return asdict(self)


def project_root():
    """Return the project root directory (parent of src/)."""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def evaluation_input_path(file_name):
    """Path of a file inside evaluation/inputs/ at the project root."""
    return os.path.join(project_root(), "evaluation", "inputs", file_name)


def _failure(message):
    return {"success": False, "maze_matrix": None, "metadata": None,
            "error": message, "warning": None}


class DataManager:
    """Persists maze matrices as .npy files with JSON metadata sidecars."""

    def __init__(self, save_path=None, load_path=None):
        self.save_path = save_path
        self.load_path = load_path

    def save(self, maze_matrix, save_path=None, metadata=None) -> dict:
        """Save a maze matrix.

        Returns:
            dict with keys: success, path, metadata_path, error.
        """
        path = save_path if save_path is not None else self.save_path
        if not isinstance(path, str) or not path.strip():
            return {"success": False, "path": None, "metadata_path": None,
                    "error": "save_path must be a non-empty string"}
        err = check_matrix(maze_matrix)
        if err is not None:
            return {"success": False, "path": None, "metadata_path": None, "error": err}

        if isinstance(metadata, MazeMetadata):
            meta = metadata.to_dict()
        elif metadata is None:
            meta = {}
        elif isinstance(metadata, dict):
            meta = dict(metadata)
        else:
            return {"success": False, "path": None, "metadata_path": None,
                    "error": "metadata must be a dict, MazeMetadata or None"}

        if not path.lower().endswith(".npy"):
            path += ".npy"
        meta.setdefault("created_at", datetime.now().isoformat(timespec="seconds"))
        meta["shape"] = [int(x) for x in maze_matrix.shape]
        meta["format"] = "npy"
        meta_path = os.path.splitext(path)[0] + ".json"
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze_matrix)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return {"success": False, "path": None, "metadata_path": None,
                    "error": f"failed to save maze: {exc}"}
        self.save_path = path
        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load(self, load_path=None) -> dict:
        """Load a maze matrix and its metadata.

        Returns:
            dict with keys: success, maze_matrix, metadata, error, warning.
        """
        path = load_path if load_path is not None else self.load_path
        if not isinstance(path, str) or not path.strip():
            return _failure("load_path must be a non-empty string")
        if not os.path.isfile(path) and os.path.isfile(path + ".npy"):
            path = path + ".npy"
        if not os.path.isfile(path):
            return _failure(f"file not found: {path}")
        try:
            matrix = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return _failure(f"failed to load '{path}': {exc}")
        err = check_matrix(matrix)
        if err is not None:
            return _failure(err)

        metadata = {}
        warning = None
        meta_path = os.path.splitext(path)[0] + ".json"
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata = loaded
                else:
                    warning = "metadata file does not contain a JSON object"
            except (OSError, json.JSONDecodeError) as exc:
                warning = f"metadata could not be read: {exc}"
        self.load_path = path
        return {"success": True, "maze_matrix": matrix, "metadata": metadata,
                "error": None, "warning": warning}

    def validate_file(self, load_path=None, start_point=None, end_point=None) -> dict:
        """Load a file and run MazeValidator on its contents."""
        loaded = self.load(load_path)
        if not loaded["success"]:
            return {"valid": False, "errors": [loaded["error"]],
                    "error_messages": [loaded["error"]], "message": loaded["error"],
                    "loaded": False}
        result = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        result["loaded"] = True
        return result
