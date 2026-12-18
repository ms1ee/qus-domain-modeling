"""Maze validation helpers and the MazeValidator class.

Conventions used throughout the project:
    * A maze is a 2-D matrix; 0 means an open cell, 1 means a wall.
    * Coordinates are always [row, column] (tuples internally).
"""

from collections import deque
from numbers import Integral
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_binary_array(maze_matrix: Any) -> np.ndarray:
    """Convert input into a validated uint8 maze matrix with values 0/1.

    Raises:
        ValueError: for None, empty, non-2D or non-binary matrices.
        TypeError: for unsupported container types or non-numeric dtypes.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    elif isinstance(maze_matrix, (list, tuple)):
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"maze_matrix is malformed (possibly ragged rows): {exc}") from exc
    else:
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray or nested list, got {type(maze_matrix).__name__}"
        )
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze_matrix must contain numeric values, got dtype '{arr.dtype}'")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze_matrix values must be 0 (open) or 1 (wall)")
    return arr.astype(np.uint8)


def parse_point(point: Any, name: str = "point") -> Tuple[int, int]:
    """Convert a [row, column] coordinate into a tuple of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)):
        raise TypeError(
            f"{name} must be a list or tuple [row, column], got {type(point).__name__}"
        )
    if len(point) != 2:
        raise ValueError(f"{name} must contain exactly 2 values [row, column], got {len(point)}")
    for value in point:
        if isinstance(value, bool) or not isinstance(value, Integral):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
    return (int(point[0]), int(point[1]))


def check_in_bounds(point: Tuple[int, int], rows: int, cols: int, name: str = "point") -> None:
    """Raise ValueError when a coordinate lies outside the maze."""
    row, col = point
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for a {rows}x{cols} maze"
        )


def iter_open_neighbors(grid: np.ndarray, row: int, col: int):
    """Yield the in-bounds open 4-neighbours of (row, col)."""
    rows, cols = grid.shape
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row, n_col] == 0:
            yield (n_row, n_col)


def count_open_regions(grid: np.ndarray) -> int:
    """Return the number of connected components formed by open cells."""
    rows, cols = grid.shape
    seen = np.zeros((rows, cols), dtype=bool)
    regions = 0
    for row, col in np.argwhere(grid == 0):
        row, col = int(row), int(col)
        if seen[row, col]:
            continue
        regions += 1
        seen[row, col] = True
        queue = deque([(row, col)])
        while queue:
            c_row, c_col = queue.popleft()
            for n_row, n_col in iter_open_neighbors(grid, c_row, c_col):
                if not seen[n_row, n_col]:
                    seen[n_row, n_col] = True
                    queue.append((n_row, n_col))
    return regions


def is_reachable(grid: np.ndarray, start: Tuple[int, int], end: Tuple[int, int]) -> bool:
    """Return True if ``end`` can be reached from ``start`` through open cells."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for neighbor in iter_open_neighbors(grid, node[0], node[1]):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return False


def is_connected(maze_matrix: Any) -> bool:
    """Return True when all open cells of the maze form a single region."""
    grid = to_binary_array(maze_matrix)
    return count_open_regions(grid) == 1


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def __init__(self):
        self.connectivity_check = True

    def validate(
        self,
        maze_matrix: Any,
        start_point: Optional[Any] = None,
        end_point: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Validate a maze.

        Format rules: the maze must be a numpy.ndarray, 2-D, non-empty, with an
        integer or bool dtype whose values are only 0 (open) or 1 (wall).

        Returns:
            dict with keys:
                valid / is_valid (bool): True when no errors were found.
                errors / error_messages (list[str]): descriptive error messages.
                message (str): summary text.
        """
        errors: List[str] = []

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__} "
                "(incorrect data type)"
            )
            return self._result(errors)
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return self._result(errors)
        if maze_matrix.ndim != 2:
            errors.append(
                f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
            )
            return self._result(errors)
        if maze_matrix.dtype.kind not in "biu":
            errors.append(
                f"maze_matrix must have an integer or bool dtype, got '{maze_matrix.dtype}' "
                "(incorrect data type)"
            )
            return self._result(errors)

        try:
            grid = to_binary_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return self._result(errors)

        rows, cols = grid.shape
        open_count = int(np.count_nonzero(grid == 0))
        if open_count == 0:
            errors.append("maze has no open cells (every value is a wall)")

        points: Dict[str, Tuple[int, int]] = {}
        for name, value in (("start_point", start_point), ("end_point", end_point)):
            if value is None:
                continue
            try:
                point = parse_point(value, name)
                check_in_bounds(point, rows, cols, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if grid[point] == 1:
                errors.append(f"{name} {list(point)} lies on a wall")
            else:
                points[name] = point

        regions = 0
        if self.connectivity_check and open_count > 0:
            regions = count_open_regions(grid)
            if regions > 1:
                errors.append(
                    f"maze is disconnected: open cells form {regions} separate regions"
                )

        if "start_point" in points and "end_point" in points:
            if not is_reachable(grid, points["start_point"], points["end_point"]):
                errors.append(
                    f"end_point {list(points['end_point'])} is not reachable from "
                    f"start_point {list(points['start_point'])}"
                )

        return self._result(errors)

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        is_valid = not errors
        return {
            "valid": is_valid,
            "is_valid": is_valid,
            "errors": list(errors),
            "error_messages": list(errors),
            "message": "maze is valid" if is_valid else "; ".join(errors),
        }
