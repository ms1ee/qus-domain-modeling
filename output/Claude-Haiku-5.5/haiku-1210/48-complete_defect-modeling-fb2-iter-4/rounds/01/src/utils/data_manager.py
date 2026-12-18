"""Saving and loading of maze matrices together with metadata."""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

import numpy as np

from algorithms.common import prepare_maze
from maze_validator import MazeValidator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EVALUATION_INPUT_DIR = PROJECT_ROOT / "evaluation" / "inputs"
NPY_SUFFIX = ".npy"
METADATA_SUFFIX = ".meta.json"
_KNOWN_KEYS = ("size", "algorithm", "created_at", "extra")


@dataclass
class MazeMetadata:
    """Descriptive information stored alongside a maze."""

    size: Tuple[int, int] = (0, 0)
    algorithm: str = "unknown"
    created_at: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "size": [int(self.size[0]), int(self.size[1])],
            "algorithm": str(self.algorithm),
            "created_at": str(self.created_at),
            "extra": dict(self.extra),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MazeMetadata":
        if not isinstance(data, dict):
            raise TypeError("metadata must be a dictionary")
        try:
            size_raw = data.get("size", (0, 0))
            size = (int(size_raw[0]), int(size_raw[1]))
        except (TypeError, ValueError, IndexError) as exc:
            raise ValueError("metadata size must be a pair of integers") from exc
        extra = data.get("extra") or {}
        if not isinstance(extra, dict):
            raise ValueError("metadata 'extra' must be a dictionary")
        extra = dict(extra)
        for key, value in data.items():
            if key not in _KNOWN_KEYS:
                extra[key] = value
        return cls(size=size,
                   algorithm=str(data.get("algorithm", "unknown")),
                   created_at=str(data.get("created_at", "")),
                   extra=extra)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class DataManager:
    """Saves and loads maze matrices (.npy) with JSON metadata sidecars."""

    def __init__(self):
        self.save_path = ""
        self.load_path = ""
        self.load_status = "not loaded"
        self.validator = MazeValidator()

    @staticmethod
    def _fail(message: str) -> Dict[str, Any]:
        return {"success": False, "error": message}

    def save_maze(self, maze_matrix, save_path, metadata=None) -> Dict[str, Any]:
        """Save a maze matrix and its metadata.

        metadata may be None, a dict or a MazeMetadata instance.
        """
        try:
            maze = prepare_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._fail(f"invalid maze matrix: {exc}")
        if not isinstance(save_path, (str, Path)) or not str(save_path).strip():
            return self._fail("save_path must be a non-empty string")

        path = Path(save_path)
        if path.suffix == "":
            path = path.with_name(path.name + NPY_SUFFIX)
        elif path.suffix.lower() != NPY_SUFFIX:
            return self._fail(f"unsupported save format '{path.suffix}': use a .npy file")

        try:
            meta = self._build_metadata(metadata, maze.shape)
        except (TypeError, ValueError) as exc:
            return self._fail(f"invalid metadata: {exc}")

        meta_path = path.with_name(path.stem + METADATA_SUFFIX)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
            meta_path.write_text(json.dumps(meta.to_dict(), indent=2), encoding="utf-8")
        except (OSError, TypeError, ValueError) as exc:
            return self._fail(f"failed to save maze: {exc}")

        self.save_path = str(path)
        return {
            "success": True,
            "save_path": str(path),
            "metadata_path": str(meta_path),
            "metadata": meta.to_dict(),
            "error": None,
        }

    @staticmethod
    def _build_metadata(metadata, shape) -> MazeMetadata:
        rows, cols = int(shape[0]), int(shape[1])
        if metadata is None:
            return MazeMetadata(size=(rows, cols), created_at=_now())
        if isinstance(metadata, MazeMetadata):
            return MazeMetadata(size=(rows, cols),
                                algorithm=metadata.algorithm,
                                created_at=metadata.created_at or _now(),
                                extra=dict(metadata.extra))
        if isinstance(metadata, dict):
            data: Dict[str, Any] = {"algorithm": "unknown", "created_at": _now()}
            data.update(metadata)
            meta = MazeMetadata.from_dict(data)
            meta.size = (rows, cols)
            return meta
        raise TypeError("metadata must be a dict, MazeMetadata or None")

    def load_maze(self, load_path) -> Dict[str, Any]:
        """Load and validate a .npy maze file.

        Returns keys: maze_matrix (None on failure), load_status
        ('success' or 'failed'), metadata, validation (full validation
        result including connectivity), error.
        """
        self.load_path = str(load_path)
        if not isinstance(load_path, (str, Path)) or not str(load_path).strip():
            return self._load_fail("load_path must be a non-empty string")
        path = Path(load_path)
        if not path.is_file():
            return self._load_fail(f"file not found: {path}")
        if path.suffix.lower() != NPY_SUFFIX:
            return self._load_fail(f"unsupported file format '{path.suffix}': expected a .npy file")
        try:
            raw = np.load(path, allow_pickle=False)
        except Exception as exc:  # integrity check: any read failure means a bad file
            return self._load_fail(f"file is corrupted or not a valid .npy file: {exc}")
        if not isinstance(raw, np.ndarray):
            return self._load_fail("file does not contain a numpy array")
        try:
            maze = prepare_maze(raw)
        except (TypeError, ValueError) as exc:
            return self._load_fail(f"invalid maze data: {exc}")

        validation = self.validator.validate(maze)
        metadata = self._read_metadata(path, maze.shape)
        self.load_status = "success"
        return {
            "maze_matrix": maze,
            "load_status": "success",
            "metadata": metadata.to_dict(),
            "validation": validation,
            "error": None,
        }

    def _load_fail(self, message: str) -> Dict[str, Any]:
        self.load_status = "failed"
        return {"maze_matrix": None, "load_status": "failed", "metadata": None,
                "validation": None, "error": message}

    @staticmethod
    def _read_metadata(path: Path, shape) -> MazeMetadata:
        rows, cols = int(shape[0]), int(shape[1])
        meta_path = path.with_name(path.stem + METADATA_SUFFIX)
        if meta_path.is_file():
            try:
                meta = MazeMetadata.from_dict(
                    json.loads(meta_path.read_text(encoding="utf-8")))
                meta.size = (rows, cols)
                return meta
            except (OSError, ValueError, TypeError) as exc:
                warning = f"metadata sidecar unreadable: {exc}"
        else:
            warning = None
        created = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
        extra: Dict[str, Any] = {"source_file": path.name}
        if warning:
            extra["metadata_warning"] = warning
        return MazeMetadata(size=(rows, cols), algorithm="unknown",
                            created_at=created, extra=extra)

    def load_evaluation_input(self, name: str = "disconnected_maze.npy") -> Dict[str, Any]:
        """Load a file from evaluation/inputs/ (e.g. disconnected_maze.npy)."""
        return self.load_maze(EVALUATION_INPUT_DIR / name)
