"""Maze format validation and shared coordinate/connectivity helpers."""

from collections import deque

import numpy as np

from config import PATH_VALUE, WALL_VALUE, NEIGHBOR_OFFSETS


def to_maze_array(maze_matrix):
    """Convert input to a non-empty 2D integer numpy array.

    Raises:
        TypeError: if the input type or data type is incorrect.
        ValueError: if the input is empty, cannot be converted, or is not 2D.
    """
    if maze_matrix is None:
        raise TypeError("maze matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    elif isinstance(maze_matrix, (list, tuple)):
        try:
            arr = np.array(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise ValueError(
                f"maze matrix could not be converted to a numeric array: {exc}") from exc
    else:
        raise TypeError(
            f"maze matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}")
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got shape {arr.shape}")
    if arr.dtype.kind not in ("b", "i", "u"):
        raise TypeError(f"maze matrix must have an integer data type, got {arr.dtype}")
    return arr


def invalid_values(arr):
    """Return a sorted list of values other than 0 and 1 (at most 10 entries)."""
    mask = ~np.isin(arr, [PATH_VALUE, WALL_VALUE])
    if not mask.any():
        return []
    values = sorted({v.item() for v in arr[mask]})
    return values[:10]


def parse_coordinate(value, name="point"):
    """Parse a [row, column] pair into a tuple of Python ints.

    Raises:
        TypeError: if the value is not a pair of integers.
        ValueError: if the pair does not have exactly two entries.
    """
    if value is None or isinstance(value, (str, bytes)):
        raise TypeError(f"{name} must be a [row, column] pair, got {value!r}")
    try:
        seq = list(value)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] pair, got {value!r}") from exc
    if len(seq) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates, got {len(seq)}")
    result = []
    for item in seq:
        if isinstance(item, (bool, np.bool_)):
            raise TypeError(f"{name} coordinates must be integers, got bool")
        if isinstance(item, (int, np.integer)):
            result.append(int(item))
        elif isinstance(item, (float, np.floating)) and float(item).is_integer():
            result.append(int(item))
        else:
            raise TypeError(f"{name} coordinates must be integers, got {item!r}")
    return (result[0], result[1])


def is_in_bounds(point, shape):
    """Return True if the [row, column] point lies inside a matrix of the given shape."""
    return 0 <= point[0] < shape[0] and 0 <= point[1] < shape[1]


def is_reachable(grid, start, end):
    """BFS reachability on a boolean grid where True marks an open cell."""
    if not grid or not grid[0]:
        return False
    if start == end:
        return True
    rows = len(grid)
    cols = len(grid[0])
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] and (nr, nc) not in seen:
                if (nr, nc) == end:
                    return True
                seen.add((nr, nc))
                queue.append((nr, nc))
    return False


def count_components(grid):
    """Count connected components of open cells in a boolean grid."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    seen = [[False] * cols for _ in range(rows)]
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] and not seen[r][c]:
                count += 1
                seen[r][c] = True
                stack = [(r, c)]
                while stack:
                    cr, cc = stack.pop()
                    for dr, dc in NEIGHBOR_OFFSETS:
                        nr, nc = cr + dr, cc + dc
                        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] and not seen[nr][nc]:
                            seen[nr][nc] = True
                            stack.append((nr, nc))
    return count


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def __init__(self, check_values_only=False):
        self.check_values_only = check_values_only

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys:
            valid (bool), is_valid (bool), error_messages (list[str]), error (str or None)
        """
        if self.check_values_only:
            return self._validate_values_only(maze_matrix)

        try:
            arr = to_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._result([str(exc)])

        errors = []
        bad = invalid_values(arr)
        if bad:
            errors.append(f"maze matrix contains values other than 0 and 1: {bad}")

        start = None
        end = None
        for label, point in (("start", start_point), ("end", end_point)):
            if point is None:
                continue
            try:
                coord = parse_coordinate(point, f"{label} point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if not is_in_bounds(coord, arr.shape):
                errors.append(
                    f"{label} point {list(coord)} is out of bounds for maze shape {arr.shape}")
                continue
            if arr[coord] != PATH_VALUE:
                errors.append(f"{label} point {list(coord)} lies on a wall")
                continue
            if label == "start":
                start = coord
            else:
                end = coord

        if start is not None and end is not None and not bad:
            grid = (arr == PATH_VALUE).tolist()
            if not is_reachable(grid, start, end):
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}")
        return self._result(errors)

    def _validate_values_only(self, maze_matrix):
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # pragma: no cover - defensive
            return self._result([f"maze matrix could not be read: {exc}"])
        if arr.size == 0:
            return self._result(["maze matrix is empty"])
        if arr.dtype.kind not in ("b", "i", "u"):
            return self._result([f"maze matrix must be numeric, got dtype {arr.dtype}"])
        bad = invalid_values(arr)
        if bad:
            return self._result([f"maze matrix contains values other than 0 and 1: {bad}"])
        return self._result([])

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "is_valid": not errors,
            "error_messages": list(errors),
            "error": "; ".join(errors) if errors else None,
        }
