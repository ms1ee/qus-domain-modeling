"""Save and load maze matrices in numpy (.npy) format together with metadata."""

import datetime
import os

import numpy as np

from algorithms.grid_utils import coerce_maze

FORMAT_TAG = "maze-npy-v1"


class DataManager:
    """Persist maze matrices and metadata to .npy files.

    Attributes:
        save_path: path of the last successful save.
        load_path: path of the last successful load.
    """

    def __init__(self):
        self.save_path = None
        self.load_path = None

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        Returns:
            dict with saved (bool), save_path, file_size (bytes), metadata and error.
        """
        try:
            arr = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._save_failure(str(exc))
        if not isinstance(save_path, str) or not save_path.strip():
            return self._save_failure("save_path must be a non-empty string")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dict or None")

        path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
        meta = dict(metadata or {})
        meta.setdefault("size", int(arr.shape[0]))
        meta.setdefault("algorithm", "unknown")
        meta["created_at"] = datetime.datetime.now().isoformat(timespec="seconds")
        meta["shape"] = list(arr.shape)
        payload = {"format": FORMAT_TAG, "maze_matrix": arr, "metadata": meta}

        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, np.array(payload, dtype=object), allow_pickle=True)
            file_size = os.path.getsize(path)
        except (OSError, ValueError) as exc:
            return self._save_failure(f"failed to save maze to '{path}': {exc}")

        self.save_path = path
        return {
            "saved": True,
            "save_path": path,
            "file_size": int(file_size),
            "metadata": meta,
            "error": None,
        }

    def load_maze(self, load_path):
        """Load a maze from a .npy file and parse its metadata.

        Plain numeric .npy arrays are also accepted; their metadata is derived
        from the matrix itself.

        Returns:
            dict with loaded (bool), maze_matrix, metadata, file_size and error.
        """
        if not isinstance(load_path, str) or not load_path.strip():
            return self._load_failure("load_path must be a non-empty string")
        if not os.path.isfile(load_path):
            return self._load_failure(f"file not found: '{load_path}'")
        if not load_path.lower().endswith(".npy"):
            return self._load_failure("unsupported file format: expected a .npy file")
        file_size = os.path.getsize(load_path)
        if file_size == 0:
            return self._load_failure("file is empty")

        try:
            raw = np.load(load_path, allow_pickle=True)
        except Exception as exc:  # noqa: BLE001
            return self._load_failure(f"corrupted or unreadable .npy file: {exc}")

        if isinstance(raw, np.ndarray) and raw.dtype == object and raw.shape == ():
            payload = raw.item()
            if isinstance(payload, dict) and "maze_matrix" in payload:
                matrix = payload["maze_matrix"]
                metadata = dict(payload.get("metadata") or {})
            else:
                return self._load_failure("unrecognized object payload in .npy file")
        else:
            matrix = raw
            metadata = {}

        try:
            arr = coerce_maze(matrix)
        except (TypeError, ValueError) as exc:
            return self._load_failure(f"invalid maze matrix in file: {exc}")

        metadata.setdefault("size", int(arr.shape[0]))
        metadata.setdefault("algorithm", "unknown")
        metadata.setdefault("created_at", None)
        metadata["file_size"] = int(file_size)
        self.load_path = load_path
        return {
            "loaded": True,
            "maze_matrix": arr,
            "metadata": metadata,
            "file_size": int(file_size),
            "error": None,
        }

    @staticmethod
    def _save_failure(message):
        return {"saved": False, "save_path": None, "file_size": 0, "metadata": None,
                "error": message}

    @staticmethod
    def _load_failure(message):
        return {"loaded": False, "maze_matrix": None, "metadata": {}, "file_size": 0,
                "error": message}
