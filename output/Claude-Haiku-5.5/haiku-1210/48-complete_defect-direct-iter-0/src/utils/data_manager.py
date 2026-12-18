"""Saving and loading maze matrices with metadata."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import count_open_regions, to_matrix
from config import MAZE_FILE_SUFFIX, METADATA_FILE_SUFFIX, PATH, WALL


class DataManager:
    """Persists maze matrices as .npy files with JSON metadata sidecars."""

    def save_maze(
        self,
        maze_matrix: Any,
        save_path: Any,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Save a maze matrix to ``save_path`` (.npy; added if no suffix given).

        Metadata is written to a ``.json`` file next to the matrix.

        Returns:
            dict with success (bool), message (str), path and metadata_path.
        """
        try:
            maze = to_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._result(False, f"save failed: {exc}")
        if save_path is None or str(save_path).strip() == "":
            return self._result(False, "save_path must be a non-empty path")
        if metadata is not None and not isinstance(metadata, dict):
            return self._result(False, "metadata must be a dict or None")

        path = Path(save_path)
        if path.suffix == "":
            path = path.with_suffix(MAZE_FILE_SUFFIX)
        elif path.suffix.lower() != MAZE_FILE_SUFFIX:
            return self._result(False, f"unsupported file format '{path.suffix}', expected .npy")
        meta_path = path.with_suffix(METADATA_FILE_SUFFIX)

        record: Dict[str, Any] = {
            "shape": list(maze.shape),
            "dtype": str(maze.dtype),
            "wall_count": int(np.count_nonzero(maze == WALL)),
            "open_count": int(np.count_nonzero(maze == PATH)),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if metadata:
            try:
                record["user_metadata"] = json.loads(json.dumps(metadata, default=str))
            except (TypeError, ValueError) as exc:
                return self._result(False, f"metadata cannot be serialised: {exc}")

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
            meta_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        except OSError as exc:
            return self._result(False, f"save failed: {exc}")

        return {
            "success": True,
            "message": f"maze saved to {path}",
            "path": str(path),
            "metadata_path": str(meta_path),
        }

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load a .npy maze and parse its metadata.

        Returns:
            dict with maze_matrix (uint8 ndarray or None), load_status
            (dict with success, message, path) and metadata (dict).
        """
        if load_path is None or str(load_path).strip() == "":
            return self._load_failure("load_path must be a non-empty path")
        path = Path(load_path)
        if not path.exists():
            return self._load_failure(f"file not found: {path}")
        if not path.is_file():
            return self._load_failure(f"path is not a file: {path}")
        if path.suffix.lower() != MAZE_FILE_SUFFIX:
            return self._load_failure(
                f"unsupported file format '{path.suffix}', expected .npy"
            )
        try:
            raw = np.load(path, allow_pickle=False)
        except Exception as exc:  # noqa: BLE001 - any read failure means corrupt file
            return self._load_failure(f"file is corrupted or not a valid numpy file: {exc}")
        if not isinstance(raw, np.ndarray):
            return self._load_failure("file does not contain a single numpy array")
        try:
            maze = to_matrix(raw)
        except (TypeError, ValueError) as exc:
            return self._load_failure(f"maze integrity check failed: {exc}")

        metadata = self._auto_metadata(path, maze)
        return {
            "maze_matrix": maze,
            "load_status": {
                "success": True,
                "message": f"loaded maze from {path}",
                "path": str(path),
            },
            "metadata": metadata,
        }

    @staticmethod
    def _auto_metadata(path: Path, maze: np.ndarray) -> Dict[str, Any]:
        metadata: Dict[str, Any] = {
            "shape": list(maze.shape),
            "dtype": str(maze.dtype),
            "wall_count": int(np.count_nonzero(maze == WALL)),
            "open_count": int(np.count_nonzero(maze == PATH)),
            "open_regions": count_open_regions(maze),
            "file_size_bytes": path.stat().st_size,
        }
        sidecar = path.with_suffix(METADATA_FILE_SUFFIX)
        if sidecar.is_file():
            try:
                metadata["saved_metadata"] = json.loads(sidecar.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                metadata["metadata_warning"] = f"could not parse {sidecar.name}: {exc}"
        return metadata

    @staticmethod
    def _result(success: bool, message: str) -> Dict[str, Any]:
        return {"success": success, "message": message, "path": None, "metadata_path": None}

    @staticmethod
    def _load_failure(message: str) -> Dict[str, Any]:
        return {
            "maze_matrix": None,
            "load_status": {"success": False, "message": message, "path": None},
            "metadata": {},
        }
