"""Maze data persistence: save/load .npy matrices with JSON metadata sidecars."""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator

NPY_SUFFIX = ".npy"
META_SUFFIX = ".meta.json"


class DataManager:
    """Saves and loads maze matrices.

    Matrices are stored as .npy files. Metadata is stored in a sidecar file
    named "<name>.meta.json" next to the matrix.
    """

    def save_maze(
        self,
        maze_matrix: Any,
        save_path: Any,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Save a maze matrix and optional metadata.

        Returns:
            dict with success (bool), error (str or None), save_path and metadata_path.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "save_path": None,
            "metadata_path": None,
        }
        try:
            if not isinstance(save_path, (str, os.PathLike)):
                raise TypeError(f"save_path must be a string or path, got {type(save_path).__name__}")
            path = Path(save_path)
            if path.suffix == "":
                path = path.with_suffix(NPY_SUFFIX)
            if path.suffix.lower() != NPY_SUFFIX:
                raise ValueError(f"save_path must use the {NPY_SUFFIX} format, got '{path.suffix}'")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dictionary or None")

            report = MazeValidator().validate(maze_matrix, require_connected=False)
            if not report["valid"]:
                raise ValueError("Invalid maze matrix: " + report["message"])

            maze = np.asarray(maze_matrix, dtype=np.uint8)
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze)

            meta = {
                "shape": list(maze.shape),
                "dtype": str(maze.dtype),
                "saved_at": datetime.now().isoformat(timespec="seconds"),
            }
            if metadata:
                meta["user_metadata"] = metadata
            meta_path = path.with_name(path.stem + META_SUFFIX)
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh, indent=2, default=str)

            result.update(
                {"success": True, "save_path": str(path), "metadata_path": str(meta_path)}
            )
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"Failed to save maze: {exc}"
        return result

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load and validate a maze stored in .npy format.

        Returns:
            dict with success (bool), error (str or None), maze_matrix
            (numpy.ndarray uint8 or None), metadata (dict) and validation (dict or None).
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "maze_matrix": None,
            "metadata": {},
            "validation": None,
        }
        try:
            if not isinstance(load_path, (str, os.PathLike)):
                raise TypeError(f"load_path must be a string or path, got {type(load_path).__name__}")
            path = Path(load_path)
            if not path.exists():
                raise FileNotFoundError(f"file not found: {path}")
            if path.is_dir():
                raise ValueError(f"load_path is a directory, expected a {NPY_SUFFIX} file")
            if path.suffix.lower() != NPY_SUFFIX:
                raise ValueError(f"unsupported file format '{path.suffix}', expected {NPY_SUFFIX}")

            try:
                data = np.load(path, allow_pickle=False)
            except (OSError, ValueError, EOFError) as exc:
                raise ValueError(f"file is not a valid .npy file or is corrupted: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a single numpy array")

            report = MazeValidator().validate(data, require_connected=False)
            result["validation"] = report
            if not report["valid"]:
                raise ValueError("invalid maze data: " + report["message"])

            metadata: Dict[str, Any] = {
                "shape": list(data.shape),
                "dtype": str(data.dtype),
                "file": str(path),
                "connected": report["connected"],
            }
            meta_path = path.with_name(path.stem + META_SUFFIX)
            if meta_path.is_file():
                try:
                    with open(meta_path, "r", encoding="utf-8") as fh:
                        metadata["saved_metadata"] = json.load(fh)
                except (OSError, json.JSONDecodeError):
                    metadata["saved_metadata"] = None
                    metadata["metadata_warning"] = "sidecar metadata file could not be parsed"

            result.update(
                {
                    "success": True,
                    "maze_matrix": data.astype(np.uint8),
                    "metadata": metadata,
                }
            )
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"Failed to load maze: {exc}"
        return result
