"""Maze format and reachability validation."""

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import bfs_distances, to_coord


class MazeValidator:
    """Check that a maze matrix is well formed and, optionally, solvable."""

    def validate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Validate a maze.

        Checks performed:
            - maze is not None and is array-like
            - data type is integer or boolean
            - matrix is non-empty and two-dimensional
            - values are only 0 (path) or 1 (wall)
            - optional start/end points are well formed, in bounds and open
            - optional: end is reachable from start

        Returns:
            dict with valid (bool), errors (list of str) and message (str).
        """
        errors: List[str] = []
        result: Dict[str, Any] = {"valid": False, "errors": errors, "message": "", "reachable": None}

        arr, values_ok = self._check_matrix(maze_matrix, errors)

        start = end = None
        if start_point is not None:
            start = self._check_point(arr, start_point, "start_point", errors)
        if end_point is not None:
            end = self._check_point(arr, end_point, "end_point", errors)

        if arr is not None and values_ok and start is not None and end is not None:
            reachable_cells = bfs_distances(arr.astype(np.uint8), start)
            reachable = end in reachable_cells
            result["reachable"] = reachable
            if not reachable:
                errors.append(
                    f"maze is not reachable: end_point {list(end)} cannot be reached "
                    f"from start_point {list(start)}"
                )

        result["valid"] = not errors
        if errors:
            result["message"] = "Maze validation failed: " + "; ".join(errors)
        else:
            result["message"] = "Maze validation passed"
        return result

    @staticmethod
    def _check_matrix(maze_matrix, errors: List[str]) -> Tuple[Optional[np.ndarray], bool]:
        """Check type, shape and values. Returns (array or None, values_ok)."""
        if maze_matrix is None:
            errors.append("incorrect data type: maze matrix is None")
            return None, False
        if isinstance(maze_matrix, (str, bytes, dict)):
            errors.append(
                f"incorrect data type: maze matrix must be a numpy.ndarray or nested list, "
                f"got {type(maze_matrix).__name__}"
            )
            return None, False
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            errors.append(f"incorrect data type: maze matrix cannot be converted to an array ({exc})")
            return None, False
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return None, False
        if arr.dtype.kind not in "biu":
            errors.append(
                f"incorrect data type {arr.dtype}: maze matrix must contain integer or boolean values"
            )
            return None, False
        if arr.ndim != 2:
            errors.append(f"incorrect shape {arr.shape}: maze matrix must be 2-dimensional")
            return None, False
        invalid = np.unique(arr[(arr != 0) & (arr != 1)])
        if invalid.size > 0:
            errors.append(
                f"invalid values {invalid[:5].tolist()}: maze matrix may only contain 0 (path) and 1 (wall)"
            )
            return arr, False
        return arr, True

    @staticmethod
    def _check_point(arr: Optional[np.ndarray], point, name: str, errors: List[str]):
        """Validate a point against the maze; returns the coordinate tuple or None."""
        try:
            coord = to_coord(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        if arr is None:
            return coord
        rows, cols = arr.shape
        row, col = coord
        if not (0 <= row < rows and 0 <= col < cols):
            errors.append(f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})")
            return None
        if arr[row, col] != 0:
            errors.append(f"{name} [{row}, {col}] is a wall cell")
            return None
        return coord
