"""Maze format and connectivity validation.

Provides shared input-normalisation helpers (used by generators, solvers and
data management) and the MazeValidator class.
"""

from collections import deque

import numpy as np

from config import PATH_VALUE, WALL_VALUE, NEIGHBOR_OFFSETS


def normalize_matrix(maze_matrix):
    """Check a maze matrix and convert it to a uint8 numpy array.

    Returns:
        (array, None) on success, or (None, error_message) on failure.
    """
    if maze_matrix is None:
        return None, "maze_matrix must not be None"
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    elif isinstance(maze_matrix, (list, tuple)):
        try:
            arr = np.array(maze_matrix)
        except Exception as exc:  # ragged or otherwise unconvertible input
            return None, f"maze_matrix cannot be converted to an array: {exc}"
    else:
        return None, (
            "maze_matrix must be a numpy.ndarray or list, "
            f"got {type(maze_matrix).__name__}"
        )
    if arr.size == 0:
        return None, "maze_matrix is empty"
    if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
        return None, (
            f"maze_matrix contains non-numeric values (dtype {arr.dtype})"
        )
    if arr.ndim != 2:
        return None, f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)"
    if not np.all(np.isin(arr, [PATH_VALUE, WALL_VALUE])):
        return None, "maze_matrix values must be only 0 (path) or 1 (wall)"
    return arr.astype(np.uint8), None


def normalize_point(point, shape, name="point"):
    """Check a [row, column] coordinate against a matrix shape.

    Returns:
        ((row, col), None) on success, or (None, error_message) on failure.
    """
    if point is None:
        return None, f"{name} is missing"
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        return None, f"{name} must be a [row, column] pair"
    values = []
    for v in point:
        if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
            return None, f"{name} coordinates must be integers, got {v!r}"
        values.append(int(v))
    r, c = values
    if not (0 <= r < shape[0] and 0 <= c < shape[1]):
        return None, (
            f"{name} [{r}, {c}] is out of bounds for maze shape {tuple(shape)}"
        )
    return (r, c), None


def flood_fill(open_mask, seed):
    """Return the list of open cells 4-connected to ``seed``."""
    rows, cols = open_mask.shape
    visited = {seed}
    queue = deque([seed])
    while queue:
        r, c = queue.popleft()
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and open_mask[nr, nc]:
                if (nr, nc) not in visited:
                    visited.add((nr, nc))
                    queue.append((nr, nc))
    return list(visited)


def count_components(maze_matrix):
    """Count the separate connected regions of open cells in a normalised maze."""
    open_mask = maze_matrix == PATH_VALUE
    rows, cols = maze_matrix.shape
    seen = np.zeros(maze_matrix.shape, dtype=bool)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if open_mask[r, c] and not seen[r, c]:
                count += 1
                for rr, cc in flood_fill(open_mask, (r, c)):
                    seen[rr, cc] = True
    return count


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks format (numeric, 2-D, non-empty, values only 0/1), optional
        start/end coordinates (integers, in bounds, on open cells), that the
        open cells form a single connected region, and that start and end are
        mutually reachable when both are given.

        Returns:
            dict with keys ``valid`` (bool), ``errors`` (list[str]),
            ``error`` (joined message or None) and ``message`` (str).
        """
        arr, err = normalize_matrix(maze_matrix)
        if err:
            return self._result([err])

        errors = []
        start = end = None
        if start_point is not None:
            start, err = normalize_point(start_point, arr.shape, "start_point")
            if err:
                errors.append(err)
                start = None
            elif arr[start] == WALL_VALUE:
                errors.append("start_point is on a wall")
                start = None
        if end_point is not None:
            end, err = normalize_point(end_point, arr.shape, "end_point")
            if err:
                errors.append(err)
                end = None
            elif arr[end] == WALL_VALUE:
                errors.append("end_point is on a wall")
                end = None

        open_mask = arr == PATH_VALUE
        if not open_mask.any():
            errors.append("maze contains no open path cells")
        else:
            components = count_components(arr)
            if components > 1:
                errors.append(
                    f"maze is disconnected: open cells form {components} separate regions"
                )
            if start is not None and end is not None:
                reachable = set(flood_fill(open_mask, start))
                if end not in reachable:
                    errors.append("no path exists between start_point and end_point")

        return self._result(errors)

    @staticmethod
    def _result(errors):
        valid = len(errors) == 0
        return {
            "valid": valid,
            "errors": errors,
            "error": None if valid else "; ".join(errors),
            "message": "Maze is valid." if valid else "Maze validation failed.",
        }
