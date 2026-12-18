"""Maze format validation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import is_reachable, normalize_point
from config import PATH_VALUE, WALL_VALUE


class MazeValidator:
    """Check maze matrices and optional start/end points for format errors."""

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Validate a maze.

        Detects non-numeric data, wrong data types, wrong shapes, values other
        than 0/1, out-of-bounds or wall endpoints, and endpoints that are not
        connected. Returns ``valid`` (bool), ``errors`` (list of messages) and
        ``message`` (a summary string).
        """
        errors: List[str] = []
        arr = self._to_array(maze_matrix, errors)
        if arr is None:
            return self._result(errors)

        if arr.size == 0:
            errors.append("incorrect shape: maze matrix is empty")
            return self._result(errors)
        if arr.ndim != 2:
            errors.append(f"incorrect shape {arr.shape}: maze matrix must be 2-dimensional")
            return self._result(errors)
        if not np.issubdtype(arr.dtype, np.number):
            errors.append(f"non-numeric values in maze matrix (dtype {arr.dtype})")
            return self._result(errors)
        if not np.issubdtype(arr.dtype, np.integer):
            errors.append(f"incorrect data type {arr.dtype}: expected an integer dtype such as uint8")

        invalid = ~np.isin(arr, (PATH_VALUE, WALL_VALUE))
        if invalid.any():
            count = int(invalid.sum())
            row, col = [int(v) for v in np.argwhere(invalid)[0]]
            errors.append(
                f"maze contains {count} value(s) other than 0 and 1 "
                f"(first at [{row}, {col}] = {arr[row, col]})"
            )

        start = self._check_point(arr, start_point, "start_point", errors)
        end = self._check_point(arr, end_point, "end_point", errors)

        if (
            start is not None
            and end is not None
            and not invalid.any()
            and not errors
            and not is_reachable(arr, start, end)
        ):
            errors.append(f"end point {end} is not reachable from start point {start}")

        return self._result(errors)

    def _to_array(self, maze_matrix: Any, errors: List[str]) -> Optional[np.ndarray]:
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            return maze_matrix
        if isinstance(maze_matrix, (list, tuple)):
            try:
                return np.asarray(maze_matrix)
            except (TypeError, ValueError) as exc:
                errors.append(f"maze matrix cannot be converted to an array: {exc}")
                return None
        errors.append(f"unsupported maze type {type(maze_matrix).__name__}; expected numpy.ndarray or list")
        return None

    @staticmethod
    def _check_point(arr: np.ndarray, point: Any, name: str, errors: List[str]) -> Optional[List[int]]:
        if point is None:
            return None
        try:
            p = normalize_point(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        rows, cols = arr.shape
        if not (0 <= p[0] < rows and 0 <= p[1] < cols):
            errors.append(f"{name} {p} is out of bounds for maze of shape {rows}x{cols}")
            return None
        if arr[p[0], p[1]] != PATH_VALUE:
            errors.append(f"{name} {p} is a wall cell")
            return None
        return p

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        valid = not errors
        return {
            "valid": valid,
            "errors": list(errors),
            "message": "Maze is valid." if valid else "; ".join(errors),
        }
