"""Save, load and describe maze data in .npy format with JSON metadata sidecars."""

import json
from datetime import datetime
from pathlib import Path

import numpy as np

from config import METADATA_FILE_SUFFIX, MAZE_FILE_SUFFIX
from utils.grid import check_matrix


class DataManager:
    """Persist maze matrices as .npy files with optional JSON metadata."""

    @staticmethod
    def _save_fail(save_path, message):
        return {
            "saved": False,
            "save_path": str(save_path),
            "metadata_path": None,
            "file_size_bytes": 0,
            "metadata_size_bytes": 0,
            "total_size_bytes": 0,
            "error": message,
        }

    @staticmethod
    def _load_fail(load_path, message):
        return {
            "loaded": False,
            "load_path": str(load_path),
            "maze_matrix": None,
            "metadata": None,
            "original_dtype": None,
            "error": message,
        }

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to a .npy file.

        The metadata dictionary is written to a sidecar .json file next to the
        .npy file (same stem), which avoids pickled objects.

        Args:
            maze_matrix: 2D maze matrix (0 path, 1 wall).
            save_path: Destination path ending in ".npy".
            metadata: Optional JSON-serializable dict.

        Returns:
            dict with saved (bool), save_path, metadata_path, file_size_bytes,
            metadata_size_bytes, total_size_bytes and error (None on success).
        """
        if save_path is None or str(save_path).strip() == "":
            return self._save_fail(save_path, "save_path must be a non-empty string")
        path = Path(save_path)
        if path.suffix.lower() != MAZE_FILE_SUFFIX:
            return self._save_fail(save_path, f"save_path must end with {MAZE_FILE_SUFFIX}")
        try:
            maze = check_matrix(maze_matrix)
        except ValueError as exc:
            return self._save_fail(save_path, f"cannot save invalid maze: {exc}")
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            return self._save_fail(save_path, "metadata must be a dict or None")

        info = dict(metadata)
        info.update({
            "shape": list(maze.shape),
            "dtype": "uint8",
            "wall_count": int(np.count_nonzero(maze == 1)),
            "path_count": int(np.count_nonzero(maze == 0)),
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        })
        try:
            meta_text = json.dumps(info, indent=2)
        except (TypeError, ValueError) as exc:
            return self._save_fail(save_path, f"metadata is not JSON-serializable: {exc}")

        meta_path = path.with_suffix(METADATA_FILE_SUFFIX)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "wb") as handle:
                np.save(handle, maze, allow_pickle=False)
            meta_path.write_text(meta_text, encoding="utf-8")
        except OSError as exc:
            return self._save_fail(save_path, f"failed to write files: {exc}")

        npy_size = path.stat().st_size
        meta_size = meta_path.stat().st_size
        return {
            "saved": True,
            "save_path": str(path),
            "metadata_path": str(meta_path),
            "file_size_bytes": npy_size,
            "metadata_size_bytes": meta_size,
            "total_size_bytes": npy_size + meta_size,
            "error": None,
        }

    def load_maze(self, load_path):
        """Load a maze from a .npy file and parse its metadata sidecar.

        The file format and matrix content are validated (numeric, 2D,
        values 0/1); connectivity is not enforced here so that disconnected
        mazes can still be loaded and validated with MazeValidator.

        Returns:
            dict with loaded (bool), load_path, maze_matrix (uint8 ndarray),
            metadata (dict), original_dtype (str) and error (None on success).
        """
        if load_path is None or str(load_path).strip() == "":
            return self._load_fail(load_path, "load_path must be a non-empty string")
        path = Path(load_path)
        if not path.is_file():
            return self._load_fail(load_path, f"file not found: {load_path}")
        if path.suffix.lower() != MAZE_FILE_SUFFIX:
            return self._load_fail(load_path, f"file must have a {MAZE_FILE_SUFFIX} extension")
        try:
            with open(path, "rb") as handle:
                raw = np.load(handle, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._load_fail(load_path, f"file is not a valid .npy file or is corrupted: {exc}")
        if not isinstance(raw, np.ndarray):
            return self._load_fail(load_path, "file does not contain a numpy array")
        original_dtype = str(raw.dtype)
        try:
            maze = check_matrix(raw)
        except ValueError as exc:
            return self._load_fail(load_path, f"loaded data failed format validation: {exc}")

        metadata = self._read_metadata(path)
        metadata.setdefault("shape", list(maze.shape))
        metadata.setdefault("wall_count", int(np.count_nonzero(maze == 1)))
        metadata.setdefault("path_count", int(np.count_nonzero(maze == 0)))
        return {
            "loaded": True,
            "load_path": str(path),
            "maze_matrix": maze,
            "metadata": metadata,
            "original_dtype": original_dtype,
            "error": None,
        }

    @staticmethod
    def _read_metadata(npy_path):
        """Parse the JSON sidecar of a .npy file; returns {} if absent or unreadable."""
        meta_path = npy_path.with_suffix(METADATA_FILE_SUFFIX)
        if not meta_path.is_file():
            return {}
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return {"metadata_warning": f"could not parse metadata: {exc}"}
        if not isinstance(data, dict):
            return {"metadata_warning": "metadata file does not contain a JSON object"}
        return data
