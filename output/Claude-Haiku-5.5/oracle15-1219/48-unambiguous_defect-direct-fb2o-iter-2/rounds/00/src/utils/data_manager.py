"""Saving and loading mazes in .npy (matrix + .meta.json sidecar) or .json format."""

import datetime
import json
import os

import numpy as np

from algorithms.common import MazeError, coerce_maze
from config import METADATA_SUFFIX, SUPPORTED_MAZE_EXTENSIONS
from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices together with optional metadata."""

    FORMAT_VERSION = 1

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze.

        .npy: the matrix is written with numpy; metadata goes to '<name>.meta.json'.
        .json: matrix and metadata are written in one JSON object.
        Paths without an extension receive '.npy'.

        Args:
            maze_matrix: numpy array or list (0 path, 1 wall).
            save_path: destination file path.
            metadata: optional dict of JSON-serialisable metadata.

        Returns:
            dict with keys: success, path, metadata_path, metadata, error.
        """
        result = {"success": False, "path": None, "metadata_path": None,
                  "metadata": None, "error": None}
        try:
            maze = coerce_maze(maze_matrix)
            if not isinstance(save_path, str) or not save_path.strip():
                raise MazeError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise MazeError("metadata must be a dict or None")

            ext = os.path.splitext(save_path)[1].lower()
            if ext == "":
                save_path += ".npy"
                ext = ".npy"
            if ext not in SUPPORTED_MAZE_EXTENSIONS:
                raise MazeError(
                    f"unsupported save format {ext!r}; use one of {SUPPORTED_MAZE_EXTENSIONS}"
                )

            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)

            meta = {
                "format_version": self.FORMAT_VERSION,
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "saved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
            meta.update(metadata or {})
            meta_json = json.loads(json.dumps(meta, default=str))

            if ext == ".npy":
                with open(save_path, "wb") as handle:
                    np.save(handle, maze)
                meta_path = os.path.splitext(save_path)[0] + METADATA_SUFFIX
                with open(meta_path, "w", encoding="utf-8") as handle:
                    json.dump(meta_json, handle, indent=2)
            else:
                meta_path = save_path
                payload = {"maze_matrix": maze.tolist(), "metadata": meta_json}
                with open(save_path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)

            result.update(success=True, path=save_path, metadata_path=meta_path,
                          metadata=meta_json)
        except MazeError as exc:
            result["error"] = str(exc)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"failed to save maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a maze from .npy or .json and validate its structure.

        Structural problems (unreadable file, non-numeric data) make the load
        fail. Connectivity problems are reported in 'validation' while the
        matrix is still returned, so the caller can inspect it.

        Args:
            load_path: path to a .npy or .json maze file.

        Returns:
            dict with keys: success, maze_matrix, metadata, validation, error.
        """
        result = {"success": False, "maze_matrix": None, "metadata": {},
                  "validation": None, "error": None}
        try:
            if not isinstance(load_path, str):
                raise MazeError("load_path must be a string")
            if not os.path.isfile(load_path):
                raise MazeError(f"file not found: {load_path}")

            ext = os.path.splitext(load_path)[1].lower()
            metadata = {}
            if ext == ".npy":
                try:
                    raw = np.load(load_path, allow_pickle=False)
                except (ValueError, OSError) as exc:
                    raise MazeError(f"cannot read .npy file: {exc}") from exc
                meta_path = os.path.splitext(load_path)[0] + METADATA_SUFFIX
                if os.path.isfile(meta_path):
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        metadata = json.load(handle)
            elif ext == ".json":
                with open(load_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    raise MazeError("JSON maze file must contain a 'maze_matrix' key")
                raw = payload["maze_matrix"]
                metadata = payload.get("metadata", {}) or {}
            else:
                raise MazeError(
                    f"unsupported file format {ext!r}; use one of {SUPPORTED_MAZE_EXTENSIONS}"
                )

            maze = coerce_maze(raw)
            validation = MazeValidator().validate(maze)
            result.update(success=True, maze_matrix=maze, metadata=metadata,
                          validation=validation)
        except MazeError as exc:
            result["error"] = str(exc)
        except (OSError, ValueError) as exc:
            result["error"] = f"failed to load maze: {exc}"
        return result
