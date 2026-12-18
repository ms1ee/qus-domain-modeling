"""Maze matrix and coordinate validation."""

from collections import deque

import numpy as np

from algorithms.common import MOVES_4, normalize_point
from config import PASSAGE, WALL


def reachable_cells(grid, start):
    """Return the set of passage cells reachable from start (4-directional BFS).

    Args:
        grid: 2-D uint8 numpy array of 0 and 1.
        start: (row, col) tuple of an open cell.

    Returns:
        set[tuple[int, int]]: Reachable passage coordinates, including start.
    """
    rows, cols = grid.shape
    seen = {start}
    queue = deque([start])
    while queue:
        row, col = queue.popleft()
        for d_row, d_col in MOVES_4:
            n_row, n_col = row + d_row, col + d_col
            if (
                0 <= n_row < rows
                and 0 <= n_col < cols
                and grid[n_row, n_col] == PASSAGE
                and (n_row, n_col) not in seen
            ):
                seen.add((n_row, n_col))
                queue.append((n_row, n_col))
    return seen


def is_connected(grid, start, end):
    """Return True if end is reachable from start through passages."""
    return end in reachable_cells(grid, start)


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix and optional endpoints.

        Args:
            maze_matrix: Maze data (numpy.ndarray or nested list).
            start_point: Optional [row, column] start coordinate.
            end_point: Optional [row, column] end coordinate.

        Returns:
            dict: {"valid": bool, "errors": list[str], "error_message": str}
        """
        errors = []
        try:
            grid = np.asarray(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._build_result([f"maze matrix cannot be converted to an array: {exc}"])

        if grid.size == 0:
            errors.append("maze matrix is empty")
        elif grid.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {grid.ndim} dimension(s)")
        elif grid.dtype != np.bool_ and not np.issubdtype(grid.dtype, np.number):
            errors.append(f"maze matrix must contain numeric values, got dtype {grid.dtype}")
        else:
            invalid_values = np.unique(grid[~np.isin(grid, (PASSAGE, WALL))])
            if invalid_values.size > 0:
                sample = ", ".join(str(v) for v in invalid_values[:5])
                errors.append(
                    f"maze matrix values must be 0 (passage) or 1 (wall); invalid values found: {sample}"
                )

        if not errors and (start_point is not None or end_point is not None):
            rows, cols = grid.shape
            grid_u8 = grid.astype(np.uint8)
            points = {}
            for name, point in (("start_point", start_point), ("end_point", end_point)):
                if point is None:
                    continue
                try:
                    position = normalize_point(point, rows, cols, name)
                except ValueError as exc:
                    errors.append(str(exc))
                    continue
                if grid_u8[position[0], position[1]] == WALL:
                    errors.append(f"{name} {position} is a wall")
                else:
                    points[name] = (position[0], position[1])

            if len(points) == 2 and not errors:
                if not is_connected(grid_u8, points["start_point"], points["end_point"]):
                    errors.append("start_point and end_point are not connected by any passage path")

        return self._build_result(errors)

    @staticmethod
    def _build_result(errors):
        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors),
        }
