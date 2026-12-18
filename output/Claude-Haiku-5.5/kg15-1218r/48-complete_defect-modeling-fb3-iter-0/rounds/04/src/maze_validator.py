"""Maze format and consistency validation."""

from __future__ import annotations

import numbers

import numpy as np

from algorithms.common import check_in_bounds, count_reachable, is_connected, parse_point
from config import OPEN_VALUE, WALL_VALUE


def _coerce_numeric(arr: np.ndarray):
    """Return a numeric array for object arrays whose items are all real numbers.

    Returns None when the content is not numeric.
    """
    if arr.dtype.kind != "O":
        return arr
    flat = arr.ravel().tolist()
    for item in flat:
        if isinstance(item, bool):
            continue
        if not isinstance(item, numbers.Real):
            return None
    try:
        return arr.astype(np.float64)
    except (TypeError, ValueError):
        return None


class MazeValidator:
    """Validate maze matrices and optional start/end points.

    Checks performed:
      * the matrix is non-empty, numeric, two-dimensional and contains only 0/1;
      * all open cells form one connected region;
      * optional start/end points are [row, column] integer pairs inside the
        maze, lie on open cells, and are connected to each other.

    Attributes:
        strict_mode: when True, the matrix must also use dtype uint8.
    """

    def __init__(self, strict_mode: bool = False):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze.

        Returns:
            dict with key "valid" (bool), plus "is_valid" (same value),
            "errors" and "error_messages" (lists of messages) and
            "message" (summary string).
        """
        errors = []
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return self._result(errors)
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            errors.append(f"maze matrix cannot be converted to an array: {exc}")
            return self._result(errors)
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return self._result(errors)

        numeric = _coerce_numeric(arr)
        if numeric is None:
            errors.append(f"maze matrix contains non-numeric values (dtype {arr.dtype})")
            return self._result(errors)
        arr = numeric
        if arr.dtype.kind not in ("b", "i", "u", "f"):
            errors.append(f"maze matrix contains non-numeric values (dtype {arr.dtype})")
            return self._result(errors)
        if arr.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
            return self._result(errors)

        invalid_mask = ~np.isin(arr, (0, 1))
        if invalid_mask.any():
            invalid_values = np.unique(arr[invalid_mask]).tolist()
            errors.append(
                f"maze values must be 0 or 1; found invalid values {invalid_values[:5]}"
            )
        if self.strict_mode and arr.dtype != np.uint8:
            errors.append(f"strict mode requires dtype uint8, got {arr.dtype}")
        if errors:
            return self._result(errors)

        maze = arr.astype(np.uint8)

        open_cells = np.argwhere(maze == OPEN_VALUE)
        if len(open_cells) > 0:
            first_open = (int(open_cells[0][0]), int(open_cells[0][1]))
            reachable = count_reachable(maze, first_open)
            if reachable != len(open_cells):
                errors.append(
                    f"maze is disconnected: {len(open_cells) - reachable} open cells "
                    "are unreachable from the others"
                )

        start = None
        end = None
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                p = parse_point(point, name)
                check_in_bounds(maze.shape, p, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if maze[p] == WALL_VALUE:
                errors.append(f"{name} {list(p)} lies on a wall")
                continue
            if name == "start_point":
                start = p
            else:
                end = p

        if not errors and start is not None and end is not None:
            if not is_connected(maze, start, end):
                errors.append(
                    f"start_point {list(start)} and end_point {list(end)} are not connected by open cells"
                )
        return self._result(errors)

    @staticmethod
    def _result(errors: list) -> dict:
        valid = len(errors) == 0
        return {
            "valid": valid,
            "is_valid": valid,
            "errors": list(errors),
            "error_messages": list(errors),
            "message": "maze is valid" if valid else "; ".join(errors),
        }
