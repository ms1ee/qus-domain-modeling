"""Maze format and connectivity validation."""

from __future__ import annotations

from collections import deque

import numpy as np

from algorithms.base import DIRECTIONS, check_in_bounds, parse_point


def check_maze_format(maze_matrix) -> list:
    """Check type, dtype, shape and values of a maze matrix.

    Returns:
        A list of error messages. The list is empty when the format is valid.
    """
    if not isinstance(maze_matrix, np.ndarray):
        return [f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
    if maze_matrix.size == 0:
        return ["maze_matrix is empty"]
    if maze_matrix.ndim != 2:
        return [
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions "
            f"(shape {maze_matrix.shape})"
        ]
    if maze_matrix.dtype.kind not in "biuf":
        return [f"maze_matrix must contain numeric values, got dtype {maze_matrix.dtype}"]
    errors = []
    if maze_matrix.dtype != np.uint8:
        errors.append(f"maze_matrix dtype must be uint8, got {maze_matrix.dtype}")
    invalid = ~np.isin(maze_matrix, [0, 1])
    count = int(np.count_nonzero(invalid))
    if count:
        first = maze_matrix[invalid].flat[0]
        errors.append(
            f"maze_matrix contains {count} value(s) other than 0 and 1 (first: {first})"
        )
    return errors


def reachable_cells(open_grid, start) -> set:
    """Return the set of open cells reachable from start (4-connectivity)."""
    rows, cols = open_grid.shape
    grid = open_grid.tolist()
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] and (nr, nc) not in seen:
                seen.add((nr, nc))
                queue.append((nr, nc))
    return seen


def count_components(open_grid) -> int:
    """Count connected components of open cells."""
    remaining = {(int(r), int(c)) for r, c in np.argwhere(open_grid)}
    count = 0
    while remaining:
        start = next(iter(remaining))
        remaining -= reachable_cells(open_grid, start)
        count += 1
    return count


class MazeValidator:
    """Validates maze format, start/end points and connectivity."""

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze.

        Returns:
            dict with keys:
              valid (bool), error_messages (list[str]).
        """
        try:
            return self._validate(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: validator must never crash
            return self._result([f"unexpected validation error: {exc}"])

    @staticmethod
    def _result(errors):
        return {"valid": not errors, "error_messages": list(errors)}

    def _validate(self, maze_matrix, start_point, end_point):
        errors = check_maze_format(maze_matrix)
        if errors:
            return self._result(errors)

        open_grid = maze_matrix == 0
        start = end = None
        if start_point is not None:
            try:
                start = parse_point(start_point, "start_point")
                errors.extend(filter(None, [check_in_bounds(start, maze_matrix.shape, "start_point")]))
                if not errors and maze_matrix[start] != 0:
                    errors.append(f"start_point {list(start)} is a wall")
            except ValueError as exc:
                errors.append(str(exc))
                start = None
        if end_point is not None:
            try:
                end = parse_point(end_point, "end_point")
                errors.extend(filter(None, [check_in_bounds(end, maze_matrix.shape, "end_point")]))
                if not errors and maze_matrix[end] != 0:
                    errors.append(f"end_point {list(end)} is a wall")
            except ValueError as exc:
                errors.append(str(exc))
                end = None
        if errors:
            return self._result(errors)

        if not open_grid.any():
            return self._result(["maze contains no open path cells (all walls)"])

        if start is not None:
            anchor = start
        elif end is not None:
            anchor = end
        else:
            anchor = tuple(int(v) for v in np.argwhere(open_grid)[0])

        reach = reachable_cells(open_grid, anchor)
        total_open = int(np.count_nonzero(open_grid))

        if start is not None and end is not None and end not in reach:
            errors.append(f"end_point {list(end)} is not reachable from start_point {list(start)}")

        unreachable = total_open - len(reach)
        if unreachable > 0:
            components = count_components(open_grid)
            errors.append(
                f"maze is disconnected: {unreachable} open cell(s) cannot be reached from "
                f"{list(anchor)} ({components} connected components found)"
            )
        return self._result(errors)
