"""Maze format and connectivity validation helpers."""

from collections import deque

import numpy as np

from config import PATH, WALL


def coerce_matrix(maze_matrix):
    """Check that the input is a valid maze array and return a uint8 copy.

    Requirements enforced:
        - maze_matrix must be a numpy.ndarray (lists/tuples are rejected)
        - dtype must be an integer type (floats and booleans are rejected)
        - array must be non-empty and 2-dimensional
        - values must be only 0 (path) or 1 (wall)

    Returns (array, errors). On failure array is None and errors is non-empty.
    """
    if maze_matrix is None:
        return None, ["maze_matrix must not be None"]
    if not isinstance(maze_matrix, np.ndarray):
        return None, [
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        ]
    arr = maze_matrix
    if arr.size == 0:
        return None, ["maze_matrix is empty"]
    if arr.ndim != 2:
        return None, [f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)"]
    if arr.dtype.kind not in "iu":
        return None, [
            f"incorrect data type: maze_matrix must have an integer dtype (0/1 values), got {arr.dtype}"
        ]
    bad = [v for v in np.unique(arr).tolist() if v not in (0, 1)]
    if bad:
        return None, [
            f"maze_matrix may only contain 0 (path) and 1 (wall); found invalid values {bad[:5]}"
        ]
    return arr.astype(np.uint8), []


def parse_point(point):
    """Parse a [row, col] coordinate into a tuple of Python ints.

    Raises ValueError with a description when the point is malformed.
    """
    if point is None or isinstance(point, (str, bytes)):
        raise ValueError("coordinate must be a sequence [row, col]")
    try:
        seq = list(point)
    except TypeError:
        raise ValueError("coordinate must be a sequence [row, col]")
    if len(seq) != 2:
        raise ValueError(f"coordinate must have exactly 2 components, got {len(seq)}")
    values = []
    for value in seq:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(
                f"coordinate components must be integers, got {type(value).__name__}"
            )
        values.append(int(value))
    return values[0], values[1]


def flood_fill(open_mask, visited, start):
    """Breadth-first flood fill over open cells; marks visited and returns reached count."""
    rows, cols = open_mask.shape
    queue = deque([start])
    visited[start] = True
    count = 0
    while queue:
        r, c = queue.popleft()
        count += 1
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and open_mask[nr, nc] and not visited[nr, nc]:
                visited[nr, nc] = True
                queue.append((nr, nc))
    return count


def count_components(maze_matrix):
    """Return the number of connected regions formed by open (0) cells."""
    arr = np.asarray(maze_matrix)
    open_mask = arr == PATH
    visited = np.zeros(open_mask.shape, dtype=bool)
    regions = 0
    for r, c in np.argwhere(open_mask):
        r, c = int(r), int(c)
        if visited[r, c]:
            continue
        regions += 1
        flood_fill(open_mask, visited, (r, c))
    return regions


def reachable(maze_matrix, start, end):
    """Return True if end is reachable from start through open cells."""
    arr = np.asarray(maze_matrix)
    open_mask = arr == PATH
    visited = np.zeros(open_mask.shape, dtype=bool)
    flood_fill(open_mask, visited, (int(start[0]), int(start[1])))
    return bool(visited[int(end[0]), int(end[1])])


def validate_points(arr, start_point=None, end_point=None):
    """Check start/end coordinates against an array.

    Returns (start, end, errors) where start/end are tuples or None when
    not provided or invalid.
    """
    rows, cols = arr.shape
    errors = []
    coords = []
    for label, point in (("start_point", start_point), ("end_point", end_point)):
        if point is None:
            coords.append(None)
            continue
        try:
            r, c = parse_point(point)
        except ValueError as exc:
            errors.append(f"{label} is invalid: {exc}")
            coords.append(None)
            continue
        if not (0 <= r < rows and 0 <= c < cols):
            errors.append(f"{label} {[r, c]} is out of bounds for maze shape {rows}x{cols}")
            coords.append(None)
            continue
        if arr[r, c] == WALL:
            errors.append(f"{label} {[r, c]} is a wall cell")
            coords.append(None)
            continue
        coords.append((r, c))
    return coords[0], coords[1], errors


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys:
            valid (bool), errors (list[str]), message (str)
        """
        arr, errors = coerce_matrix(maze_matrix)
        if errors:
            return self._result(errors)

        start, end, point_errors = validate_points(arr, start_point, end_point)
        errors.extend(point_errors)

        if np.any(arr == PATH):
            regions = count_components(arr)
            if regions > 1:
                errors.append(
                    f"maze is disconnected: found {regions} separate open regions"
                )
        else:
            errors.append("maze contains no open path cells")

        if start is not None and end is not None and not errors:
            if not reachable(arr, start, end):
                errors.append("end_point is not reachable from start_point")

        return self._result(errors)

    @staticmethod
    def _result(errors):
        valid = not errors
        return {
            "valid": valid,
            "errors": list(errors),
            "message": "OK" if valid else "; ".join(errors),
        }
