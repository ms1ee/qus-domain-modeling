"""Saving and loading maze data as .npy files with JSON metadata sidecars."""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np

from config import Config
from maze_validator import MazeValidator


@dataclass
class MazeMetadata:
    """Descriptive information stored alongside a saved maze."""

    algorithm: str
    size: int
    created_at: str
    file_size: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _jsonable(value: Any) -> Any:
    """Convert values to JSON-friendly equivalents."""
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return str(value)


class DataManager:
    """Persists maze matrices in .npy format with optional metadata."""

    META_SUFFIX = ".meta.json"

    def __init__(self, base_directory: Optional[str] = None,
                 config: Optional[Config] = None) -> None:
        self.config: Config = config if config is not None else Config()
        self.base_directory: str = (
            base_directory if base_directory is not None
            else str(self.config.get("data_directory", "data"))
        )
        self.validator = MazeValidator()

    def _resolve(self, path) -> str:
        path = os.fspath(path)
        return path if os.path.isabs(path) else os.path.join(self.base_directory, path)

    def _meta_path(self, npy_path: str) -> str:
        return os.path.splitext(npy_path)[0] + self.META_SUFFIX

    def save_maze(self, maze_matrix, save_path, metadata: Optional[dict] = None) -> dict:
        """Save a maze to a .npy file and its metadata to a sidecar JSON file.

        Returns a dict with keys: success, path, file_size, metadata_path, error.
        """
        result = {"success": False, "path": None, "file_size": 0,
                  "metadata_path": None, "error": None}
        try:
            if not isinstance(save_path, (str, os.PathLike)):
                raise TypeError("save_path must be a string or path-like object")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")
            errors = self.validator.check_format(maze_matrix)
            if errors:
                raise ValueError("cannot save invalid maze: " + "; ".join(errors))

            path = self._resolve(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

            maze = np.asarray(maze_matrix, dtype=np.uint8)
            np.save(path, maze, allow_pickle=False)
            file_size = os.path.getsize(path)

            user_meta = metadata or {}
            meta = MazeMetadata(
                algorithm=str(user_meta.get("algorithm", "unknown")),
                size=int(maze.shape[0]),
                created_at=datetime.now().isoformat(timespec="seconds"),
                file_size=file_size,
            )
            record = meta.to_dict()
            record["shape"] = list(maze.shape)
            record["user_metadata"] = {k: _jsonable(v) for k, v in user_meta.items()}
            meta_path = self._meta_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2)

            result.update(success=True, path=path, file_size=file_size,
                          metadata_path=meta_path)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path) -> dict:
        """Load a .npy maze, validate its format, and parse metadata.

        Returns a dict with keys: success, maze_matrix, metadata, error.
        Connectivity findings are reported under metadata['validation'].
        """
        result = {"success": False, "maze_matrix": None, "metadata": {}, "error": None}
        try:
            if not isinstance(load_path, (str, os.PathLike)):
                raise TypeError("load_path must be a string or path-like object")
            path = self._resolve(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if not path.lower().endswith(".npy"):
                raise ValueError(f"unsupported file format for {path!r}; expected .npy")
            try:
                maze = np.load(path, allow_pickle=False)
            except (ValueError, OSError, EOFError) as exc:
                raise ValueError(f"corrupted or unreadable .npy file: {exc}") from exc

            converted_from = None
            if (isinstance(maze, np.ndarray) and maze.ndim == 2
                    and np.issubdtype(maze.dtype, np.integer)
                    and maze.dtype != np.uint8 and maze.size > 0
                    and np.isin(maze, (0, 1)).all()):
                converted_from = str(maze.dtype)
                maze = maze.astype(np.uint8)

            errors = self.validator.check_format(maze)
            if errors:
                raise ValueError("invalid maze data: " + "; ".join(errors))

            metadata = {
                "file_path": path,
                "file_size": os.path.getsize(path),
                "shape": list(maze.shape),
                "rows": int(maze.shape[0]),
                "cols": int(maze.shape[1]),
                "dtype": "uint8",
            }
            if converted_from is not None:
                metadata["converted_from"] = converted_from
            meta_path = self._meta_path(path)
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        saved = json.load(handle)
                    if isinstance(saved, dict):
                        metadata.update(saved)
                except (OSError, json.JSONDecodeError):
                    metadata["metadata_warning"] = "sidecar metadata could not be parsed"
            metadata["validation"] = self.validator.validate(maze)

            result.update(success=True, maze_matrix=maze, metadata=metadata)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result
