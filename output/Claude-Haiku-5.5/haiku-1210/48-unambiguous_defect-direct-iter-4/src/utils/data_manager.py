"""Maze persistence: .npy matrix files with optional .json metadata sidecars."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

import config
from algorithms.common import validate_maze_array
from maze_validator import MazeValidator


def _jsonable(obj: Any) -> Any:
    """Recursively convert an object into JSON-serialisable Python types."""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return _jsonable(obj.tolist())
    if isinstance(obj, np.generic):
        return obj.item()
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


class DataManager:
    """Save and load maze matrices in .npy format with JSON metadata."""

    def __init__(self, validator: Optional[MazeValidator] = None) -> None:
        self.validator = validator if validator is not None else MazeValidator()

    @staticmethod
    def _normalize_npy_path(save_path: Any) -> Path:
        if save_path is None or str(save_path).strip() == "":
            raise ValueError("save_path must be a non-empty path")
        path = Path(str(save_path))
        if path.suffix.lower() != config.MAZE_FILE_EXTENSION:
            path = Path(str(path) + config.MAZE_FILE_EXTENSION)
        return path

    def save_maze(self, maze_matrix: Any, save_path: Any,
                  metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix as .npy and its metadata as a .json sidecar file.

        Returns a dict with: success, path, metadata_path, shape, connected, error.
        """
        result: Dict[str, Any] = {"success": False, "path": None, "metadata_path": None,
                                  "shape": None, "connected": None, "error": None}
        try:
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")
            grid = validate_maze_array(maze_matrix)
            path = self._normalize_npy_path(save_path)
            report = self.validator.validate(grid)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "wb") as handle:
                np.save(handle, grid, allow_pickle=False)
            meta_path = path.with_suffix(config.METADATA_FILE_EXTENSION)
            meta = {
                "format": "npy",
                "shape": [int(grid.shape[0]), int(grid.shape[1])],
                "saved_at": datetime.now(timezone.utc).isoformat(),
                "connected": bool(report["connected"]),
                "user_metadata": _jsonable(metadata or {}),
            }
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2)
            result.update(success=True, path=str(path), metadata_path=str(meta_path),
                          shape=meta["shape"], connected=meta["connected"])
        except ValueError as exc:
            result["error"] = str(exc)
        except OSError as exc:
            result["error"] = f"failed to write maze file: {exc}"
        except Exception as exc:
            result["error"] = f"unexpected error while saving maze: {exc}"
        return result

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load a maze from a .npy file and its optional .json metadata sidecar.

        Returns a dict with: success, maze_matrix, metadata, validation, valid, error.
        ``success`` reflects whether the file was read and has a valid matrix
        structure; ``valid`` reflects the full validation (including connectivity).
        """
        result: Dict[str, Any] = {"success": False, "maze_matrix": None, "metadata": {},
                                  "validation": None, "valid": False, "error": None}
        try:
            if load_path is None or str(load_path).strip() == "":
                raise ValueError("load_path must be a non-empty path")
            path = Path(str(load_path))
            if not path.exists():
                raise FileNotFoundError(f"file not found: {path}")
            if path.suffix.lower() != config.MAZE_FILE_EXTENSION:
                raise ValueError(f"unsupported file format '{path.suffix}', expected .npy")
            with open(path, "rb") as handle:
                raw = np.load(handle, allow_pickle=False)
            grid = validate_maze_array(raw)
            metadata: Dict[str, Any] = {}
            meta_path = path.with_suffix(config.METADATA_FILE_EXTENSION)
            if meta_path.exists():
                try:
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        loaded = json.load(handle)
                    if isinstance(loaded, dict):
                        metadata = loaded
                    else:
                        result["warning"] = "metadata file does not contain a JSON object"
                except (OSError, json.JSONDecodeError) as exc:
                    result["warning"] = f"metadata file could not be read: {exc}"
            validation = self.validator.validate(grid)
            result.update(success=True, maze_matrix=grid, metadata=metadata,
                          validation=validation, valid=bool(validation["valid"]))
        except ValueError as exc:
            result["error"] = str(exc)
        except FileNotFoundError as exc:
            result["error"] = str(exc)
        except OSError as exc:
            result["error"] = f"failed to read maze file: {exc}"
        except Exception as exc:
            result["error"] = f"failed to load maze: {exc}"
        return result
