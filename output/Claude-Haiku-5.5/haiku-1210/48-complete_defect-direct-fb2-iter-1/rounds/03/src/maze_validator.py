"""Maze matrix validation: format, value range, and optional start/end checks."""

from numbers import Number
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.search_utils import bfs_distances, count_components, open_mask, to_point


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze and optional endpoints.

        Format, data type, and value-range problems are errors. Content
        properties such as having no open cells or being disconnected are
        reported as warnings, except when start/end points are supplied and
        cannot be connected.

        Returns:
            dict with keys:
              valid (bool), errors (list[str]), warnings (list[str]),
              error_message (str, empty when valid), connected (bool),
              start_point / end_point (normalized [row, col] or None).
        """
        errors: List[str] = []
        warnings: List[str] = []
        start = None
        end = None
        connected = False

        try:
            maze = self._check_matrix(maze_matrix, errors)
            if maze is not None:
                open_grid = open_mask(maze)
                has_open = any(any(row) for row in open_grid)
                if not has_open:
                    warnings.append("maze contains no open (0) cells")
                start = self._check_point(start_point, "start_point", maze, errors)
                end = self._check_point(end_point, "end_point", maze, errors)
                if has_open:
                    if start is not None and end is not None:
                        if end not in bfs_distances(open_grid, start):
                            errors.append(
                                f"no path connects start {list(start)} and end {list(end)}: maze is disconnected"
                            )
                    regions = count_components(open_grid)
                    connected = regions <= 1
                    if regions > 1:
                        warnings.append(f"maze has {regions} disconnected open regions")
        except Exception as exc:  # defensive: validation must never crash the caller
            errors.append(f"unexpected validation error: {exc}")
            start = None
            end = None
            connected = False

        return {
            "valid": not errors,
            "errors": errors,
            "warnings": warnings,
            "error_message": "; ".join(errors),
            "connected": connected,
            "start_point": list(start) if start is not None else None,
            "end_point": list(end) if end is not None else None,
        }

    @staticmethod
    def _check_matrix(maze_matrix: Any, errors: List[str]) -> Optional[np.ndarray]:
        """Verify the matrix format, data type, and value range; return a uint8 array or None."""
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None

        if isinstance(maze_matrix, np.ndarray):
            arr = maze_matrix
        else:
            if isinstance(maze_matrix, (str, bytes, dict)):
                errors.append(
                    f"incorrect data type: maze matrix must be a numeric array, got {type(maze_matrix).__name__}"
                )
                return None
            try:
                arr = np.asarray(maze_matrix)
            except Exception as exc:  # ragged or otherwise unconvertible input
                errors.append(f"incorrect data type: maze matrix cannot be converted to a numeric array: {exc}")
                return None

        if arr.dtype.kind == "O":
            flat = arr.ravel().tolist()
            if not all(isinstance(x, (Number, np.number, np.bool_)) and not isinstance(x, str) for x in flat):
                errors.append("non-numeric values in maze matrix (incorrect data type)")
                return None
            try:
                arr = arr.astype(np.int64)
            except (ValueError, TypeError) as exc:
                errors.append(f"non-numeric values in maze matrix (incorrect data type): {exc}")
                return None

        if arr.dtype.kind not in ("b", "i", "u", "f"):
            errors.append(f"non-numeric values in maze matrix: dtype {arr.dtype} is not numeric")
            return None
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return None
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
            return None
        if arr.dtype.kind == "f":
            errors.append(
                f"incorrect data type: maze matrix must contain integer values 0 and 1, got dtype {arr.dtype}"
            )
            return None
        invalid = ~np.isin(arr, [0, 1])
        if invalid.any():
            sample = arr[invalid][:5].tolist()
            errors.append(
                f"maze values out of range: must be 0 (path) or 1 (wall); invalid values found, e.g. {sample}"
            )
            return None
        return arr.astype(np.uint8)

    @staticmethod
    def _check_point(value: Any, name: str, maze: np.ndarray, errors: List[str]) -> Optional[tuple]:
        """Verify a coordinate is well-formed, in bounds, and on an open cell."""
        if value is None:
            return None
        try:
            point = to_point(value, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        rows, cols = maze.shape
        r, c = point
        if not (0 <= r < rows and 0 <= c < cols):
            errors.append(f"{name} {list(point)} is out of bounds for maze shape {rows}x{cols}")
            return None
        if maze[r, c] != 0:
            errors.append(f"{name} {list(point)} is a wall (value 1)")
            return None
        return point
