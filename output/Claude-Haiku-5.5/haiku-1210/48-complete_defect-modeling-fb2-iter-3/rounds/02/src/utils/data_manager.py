"""Saving and loading of maze matrices with JSON metadata sidecars."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import check_maze_matrix
from config import Config

FORMAT_VERSION = 1


class DataManager:
    """Persists maze matrices as .npy files plus a .meta.json sidecar."""

    def __init__(self, default_save_path: Optional[str] = None, config: Optional[Config] = None) -> None:
        cfg = config if config is not None else Config()
        self.default_save_path = str(default_save_path or cfg.get("default_save_path", "outputs/mazes"))

    def save(self, maze_matrix: Any, save_path: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix to ``save_path`` (.npy) with metadata.

        Returns a dict with success, error, save_path, metadata_path.
        """
        try:
            error = check_maze_matrix(maze_matrix)
            if error is not None:
                return self._save_error(error)
            if metadata is not None and not isinstance(metadata, dict):
                return self._save_error("metadata must be a dict or None.")

            path = self._resolve_save_path(save_path)
            path.parent.mkdir(parents=True, exist_ok=True)

            maze = np.asarray(maze_matrix).astype(np.uint8)
            np.save(str(path), maze, allow_pickle=False)

            extra = dict(metadata) if metadata else {}
            generation_algorithm = extra.pop("generation_algorithm", None)
            sidecar = {
                "format_version": FORMAT_VERSION,
                "size": list(maze.shape),
                "dtype": "uint8",
                "generation_algorithm": generation_algorithm,
                "creation_time": datetime.now().isoformat(timespec="seconds"),
                "custom_fields": extra,
            }
            sidecar_path = self._sidecar_path(path)
            with open(sidecar_path, "w", encoding="utf-8") as handle:
                json.dump(sidecar, handle, indent=2, default=str)

            return {
                "success": True,
                "error": None,
                "save_path": str(path),
                "metadata_path": str(sidecar_path),
            }
        except OSError as exc:
            return self._save_error(f"Could not write maze file: {exc}")
        except Exception as exc:
            return self._save_error(f"Unexpected error while saving: {exc}")

    def load(self, load_path: Optional[str]) -> Dict[str, Any]:
        """Load a maze from a .npy file.

        Returns a dict with success, error, status ("loaded" or "failed"),
        maze_matrix (numpy.ndarray or None) and metadata (dict or None).
        """
        try:
            if load_path is None:
                return self._load_error("No load path was provided.")
            path = Path(load_path)
            if not path.exists():
                return self._load_error(f"File not found: {path}")
            if path.is_dir():
                return self._load_error(f"Expected a .npy file but got a directory: {path}")
            if path.suffix.lower() != ".npy":
                return self._load_error(f"Unsupported file format '{path.suffix}'; only .npy is supported.")
            try:
                data = np.load(str(path), allow_pickle=False)
            except Exception as exc:
                return self._load_error(f"File is corrupted or unreadable: {exc}")

            error = check_maze_matrix(data)
            if error is not None:
                return self._load_error(f"Invalid maze data in {path}: {error}")

            maze = np.asarray(data).astype(np.uint8)
            metadata = self._read_metadata(path, maze)
            return {
                "success": True,
                "error": None,
                "status": "loaded",
                "maze_matrix": maze,
                "metadata": metadata,
            }
        except Exception as exc:
            return self._load_error(f"Unexpected error while loading: {exc}")

    def _resolve_save_path(self, save_path: Optional[str]) -> Path:
        if save_path is None:
            directory = Path(self.default_save_path)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            return directory / f"maze_{stamp}.npy"
        path = Path(save_path)
        if path.is_dir():
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            return path / f"maze_{stamp}.npy"
        if path.suffix.lower() != ".npy":
            path = path.with_suffix(".npy") if path.suffix else Path(str(path) + ".npy")
        return path

    @staticmethod
    def _sidecar_path(path: Path) -> Path:
        return path.with_name(path.stem + ".meta.json")

    def _read_metadata(self, path: Path, maze: np.ndarray) -> Dict[str, Any]:
        metadata: Dict[str, Any] = {
            "size": tuple(int(v) for v in maze.shape),
            "generation_algorithm": None,
            "creation_time": None,
            "custom_fields": {},
        }
        sidecar = self._sidecar_path(path)
        if sidecar.exists():
            try:
                with open(sidecar, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    metadata["generation_algorithm"] = data.get("generation_algorithm")
                    metadata["creation_time"] = data.get("creation_time")
                    custom = data.get("custom_fields", {})
                    metadata["custom_fields"] = custom if isinstance(custom, dict) else {}
                else:
                    metadata["custom_fields"]["metadata_warning"] = "Metadata file is not a JSON object."
            except (OSError, json.JSONDecodeError) as exc:
                metadata["custom_fields"]["metadata_warning"] = f"Could not parse metadata: {exc}"
        return metadata

    @staticmethod
    def _save_error(message: str) -> Dict[str, Any]:
        return {"success": False, "error": message, "save_path": None, "metadata_path": None}

    @staticmethod
    def _load_error(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "status": "failed",
            "maze_matrix": None,
            "metadata": None,
        }
