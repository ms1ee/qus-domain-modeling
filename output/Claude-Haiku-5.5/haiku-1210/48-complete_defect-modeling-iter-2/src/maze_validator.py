"""Maze format, coordinate and connectivity validation.

Maze convention: a 2-D array where 0 is an open cell and 1 is a wall.
Coordinates are always [row, column].
"""

import warnings
from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_point(point, shape, label="Point"):
    """Convert a [row, column] point into a tuple of Python ints.

    Returns ``(point_tuple, None)`` on success or ``(None, error_message)``.
    """
    if point is None:
        return None, f"{label} is missing."
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        return None, f"{label} must be a [row, column] pair, got {point!r}."
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            return None, f"{label} coordinates must be integers, got {value!r}."
        coords.append(int(value))
    row, col = coords
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        return None, (
            f"{label} {[row, col]} is out of bounds for a maze of shape "
            f"{(rows, cols)}."
        )
    return (row, col), None


def reachable_cells(open_mask, start):
    """Return the set of open cells reachable from ``start`` (4-connectivity)."""
    rows, cols = open_mask.shape
    visited = {start}
    queue = deque([start])
    while queue:
        row, col = queue.popleft()
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if (
                0 <= n_row < rows
                and 0 <= n_col < cols
                and open_mask[n_row, n_col]
                and (n_row, n_col) not in visited
            ):
                visited.add((n_row, n_col))
                queue.append((n_row, n_col))
    return visited


def count_open_components(maze):
    """Count connected regions formed by open (0) cells."""
    open_mask = np.asarray(maze) == 0
    remaining = {
        (int(idx[0]), int(idx[1])) for idx in np.argwhere(open_mask)
    }
    components = 0
    while remaining:
        start = next(iter(remaining))
        remaining -= reachable_cells(open_mask, start)
        components += 1
    return components


class MazeValidator:
    """Validates maze matrices, points and connectivity.

    In strict mode the whole maze must be a single connected region.
    Otherwise connectivity is checked between start and end when both are
    given, and across all open cells when they are not.
    """

    def __init__(self, strict_mode=False):
        self.strict_mode = bool(strict_mode)

    @staticmethod
    def check_format(maze_matrix):
        """Return a list of format error messages (empty if the format is valid)."""
        if maze_matrix is None:
            return ["Maze matrix is None."]
        if isinstance(maze_matrix, np.ndarray):
            array = maze_matrix
        elif isinstance(maze_matrix, (list, tuple)):
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    array = np.array(maze_matrix)
            except Exception as exc:  # pragma: no cover - defensive
                return [f"Maze matrix could not be converted to an array: {exc}"]
        else:
            return [
                "Maze matrix must be a numpy.ndarray, got "
                f"{type(maze_matrix).__name__}."
            ]
        if array.size == 0:
            return ["Maze matrix is empty."]
        if array.ndim != 2:
            return [
                f"Maze matrix must be 2-dimensional, got {array.ndim} dimension(s)."
            ]
        if array.dtype.kind not in "biuf":
            return [
                f"Maze matrix contains non-numeric data (dtype {array.dtype})."
            ]
        invalid = ~np.isin(array, [0, 1])
        if np.any(invalid):
            count = int(np.count_nonzero(invalid))
            sample = array[invalid].ravel()[:3].tolist()
            return [
                "Maze matrix values must be 0 (open) or 1 (wall); "
                f"found {count} invalid value(s), e.g. {sample}."
            ]
        return []

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional start/end points.

        Returns a dict with keys:
            valid (bool), status ("success" | "failure"), error_messages (list[str]).
        """
        errors = self.check_format(maze_matrix)
        if errors:
            return self._build_result(errors)

        maze = np.asarray(maze_matrix)
        open_mask = maze == 0
        if not open_mask.any():
            errors.append("Maze contains no open cells (all values are walls).")

        start = None
        end = None
        if start_point is not None:
            start, error = normalize_point(start_point, maze.shape, "Start point")
            if error:
                errors.append(error)
            elif not open_mask[start]:
                errors.append(f"Start point {list(start)} is a wall cell.")
        if end_point is not None:
            end, error = normalize_point(end_point, maze.shape, "End point")
            if error:
                errors.append(error)
            elif not open_mask[end]:
                errors.append(f"End point {list(end)} is a wall cell.")

        if not errors:
            pair_checked = start is not None and end is not None
            if pair_checked and end not in reachable_cells(open_mask, start):
                errors.append(
                    f"No path connects start {list(start)} and end {list(end)}: "
                    "the maze is disconnected."
                )
            if self.strict_mode or not pair_checked:
                if count_open_components(maze) > 1:
                    errors.append(
                        "Maze is disconnected: open cells form more than one "
                        "connected region."
                    )
        return self._build_result(errors)

    @staticmethod
    def _build_result(errors):
        return {
            "valid": not errors,
            "status": "failure" if errors else "success",
            "error_messages": list(errors),
        }
