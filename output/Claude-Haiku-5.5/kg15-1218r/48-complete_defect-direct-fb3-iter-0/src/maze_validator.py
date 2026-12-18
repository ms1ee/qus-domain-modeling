"""Maze validation utilities.

Provides input normalisation helpers (coordinates and maze matrices) shared by
the generators, solvers and data management modules, plus the MazeValidator
class which produces validation reports.
"""

from collections import deque

import numpy as np

from config import DIRECTIONS_4, PATH, WALL


def normalize_point(point, name="point"):
    """Convert a [row, column] coordinate into a tuple of Python ints.

    Raises TypeError or ValueError with a descriptive message when the input
    is not a valid coordinate.
    """
    if point is None:
        raise ValueError(f"{name} must not be None; expected [row, column]")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(
            f"{name} must be a [row, column] sequence, got {type(point).__name__}")
    try:
        items = list(point)
    except TypeError as exc:
        raise TypeError(
            f"{name} must be a [row, column] sequence, "
            f"got {type(point).__name__}") from exc
    if len(items) != 2:
        raise ValueError(
            f"{name} must contain exactly 2 values [row, column], got {len(items)}")
    coords = []
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(
                f"{name} coordinates must be integers, got {type(value).__name__}")
        coords.append(int(value))
    return coords[0], coords[1]


def coerce_maze_matrix(maze_matrix):
    """Check a maze matrix and convert it to a uint8 numpy array.

    Returns a tuple ``(array_or_None, errors)``. ``errors`` is an empty list
    when the matrix is valid.
    """
    if maze_matrix is None:
        return None, ["maze_matrix must not be None"]
    if not isinstance(maze_matrix, (np.ndarray, list, tuple)):
        return None, [
            "maze_matrix must be a numpy.ndarray or a list, "
            f"got {type(maze_matrix).__name__}"]
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        return None, [f"maze_matrix could not be converted to an array: {exc}"]
    if arr.size == 0:
        return None, ["maze_matrix is empty"]
    if arr.ndim != 2:
        return None, [
            f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)"]
    if arr.dtype.kind not in "biuf":
        return None, [
            f"maze_matrix must contain numeric values, got dtype {arr.dtype}"]
    if arr.dtype.kind == "f":
        if not np.all(np.isfinite(arr)):
            return None, ["maze_matrix contains NaN or infinite values"]
        if not np.all(arr == np.floor(arr)):
            return None, ["maze_matrix contains non-integer values"]
    invalid = [v for v in np.unique(arr).tolist() if v not in (0, 1)]
    if invalid:
        return None, [
            "maze_matrix values must be 0 (open) or 1 (wall); "
            f"invalid values found: {invalid[:5]}"]
    return arr.astype(np.uint8), []


def _check_point(arr, point, name):
    """Return ``((row, col), None)`` for a valid open cell, else ``(None, msg)``."""
    try:
        row, col = normalize_point(point, name)
    except (TypeError, ValueError) as exc:
        return None, str(exc)
    rows, cols = arr.shape
    if not (0 <= row < rows and 0 <= col < cols):
        return None, (f"{name} [{row}, {col}] is out of bounds for a maze "
                      f"of shape {rows}x{cols}")
    if arr[row, col] != PATH:
        return None, f"{name} [{row}, {col}] is a wall cell"
    return (row, col), None


def check_points(arr, start_point, end_point):
    """Validate start and end coordinates against a maze array.

    Returns ``(start, end, errors)`` where start/end are tuples or None.
    """
    errors = []
    start, err = _check_point(arr, start_point, "start_point")
    if err:
        errors.append(err)
    end, err = _check_point(arr, end_point, "end_point")
    if err:
        errors.append(err)
    return start, end, errors


def reachable_mask(maze, start):
    """Return a boolean matrix marking open cells reachable from ``start``."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    if maze[start] != PATH:
        return seen
    seen[start] = True
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in DIRECTIONS_4:
            nr, nc = r + dr, c + dc
            if (0 <= nr < rows and 0 <= nc < cols
                    and not seen[nr, nc] and maze[nr, nc] == PATH):
                seen[nr, nc] = True
                queue.append((nr, nc))
    return seen


def count_connected_components(maze):
    """Count the connected regions formed by open cells (4-connectivity)."""
    remaining = (maze == PATH)
    count = 0
    while True:
        idx = np.argwhere(remaining)
        if idx.size == 0:
            break
        start = (int(idx[0][0]), int(idx[0][1]))
        component = reachable_mask(maze, start)
        remaining &= ~component
        count += 1
    return count


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        The maze must be a numpy.ndarray with an integer (or bool) dtype,
        two-dimensional, non-empty, and contain only the values 0 and 1.

        Returns a dict with keys:
          valid (bool), errors (list[str]), warnings (list[str]),
          message (str), connected (bool or None).
        ``connected`` is None when the matrix itself is invalid.
        When both points are given and the end cannot be reached from the
        start, the maze is reported invalid.
        """
        errors = []
        warnings = []
        connected = None

        format_errors = []
        if maze_matrix is None:
            format_errors.append("maze_matrix must not be None")
        elif not isinstance(maze_matrix, np.ndarray):
            format_errors.append(
                "maze_matrix must be a numpy.ndarray with dtype uint8, "
                f"got {type(maze_matrix).__name__}")
        elif maze_matrix.dtype.kind not in "biu":
            format_errors.append(
                "maze_matrix must have an integer dtype (uint8), "
                f"got {maze_matrix.dtype}")

        if format_errors:
            errors.extend(format_errors)
            arr = None
        else:
            arr, matrix_errors = coerce_maze_matrix(maze_matrix)
            errors.extend(matrix_errors)

        if arr is not None:
            start = None
            end = None
            if start_point is not None:
                start, err = _check_point(arr, start_point, "start_point")
                if err:
                    errors.append(err)
            if end_point is not None:
                end, err = _check_point(arr, end_point, "end_point")
                if err:
                    errors.append(err)

            if start is not None and end is not None:
                connected = bool(reachable_mask(arr, start)[end])
                if not connected:
                    errors.append(
                        f"no path exists between start_point {list(start)} and "
                        f"end_point {list(end)}: maze is disconnected")
            else:
                connected = count_connected_components(arr) == 1

            components = count_connected_components(arr)
            if components > 1:
                warnings.append(
                    f"maze has {components} disconnected open regions")

        valid = not errors
        message = "maze is valid" if valid else "; ".join(errors)
        return {
            "valid": valid,
            "errors": errors,
            "warnings": warnings,
            "message": message,
            "connected": connected,
        }
