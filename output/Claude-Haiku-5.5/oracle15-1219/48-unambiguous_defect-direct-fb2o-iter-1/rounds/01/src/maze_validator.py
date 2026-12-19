"""Maze validation and shared input-checking utilities.

Maze convention: 2-D array, 0 = open path, 1 = wall. Coordinates are [row, col].
"""

from collections import deque

import numpy as np

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_algorithm(algorithm, allowed):
    """Normalise an algorithm name and check that it is supported.

    Args:
        algorithm: Algorithm name (case-insensitive, aliases such as "a*" accepted).
        allowed: Iterable of supported canonical names.

    Returns:
        The canonical lower-case algorithm name.

    Raises:
        TypeError: If the name is not a string.
        ValueError: If the algorithm is not supported.
    """
    import config

    if not isinstance(algorithm, str):
        raise TypeError("algorithm must be a string")
    key = algorithm.strip().lower()
    key = config.ALGORITHM_ALIASES.get(key, key)
    if key not in allowed:
        raise ValueError(f"unsupported algorithm '{algorithm}'; expected one of {list(allowed)}")
    return key


def to_point(point, name="point"):
    """Convert a coordinate to a [row, col] list of Python ints.

    Raises:
        ValueError: If the point is None or does not have exactly two entries.
        TypeError: If the point is not a sequence of integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a sequence of two integers [row, col]")
    try:
        values = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a sequence of two integers [row, col]") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must have exactly two coordinates [row, col], got {len(values)}")
    result = []
    for value in values:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {type(value).__name__}")
        result.append(int(value))
    return result


def coerce_maze(maze_matrix):
    """Validate the structure of a maze matrix and return it as uint8 ndarray.

    Raises:
        ValueError: For None, empty, non-2D, or values other than 0/1.
        TypeError: For non-numeric content or values that cannot be converted.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        if isinstance(maze_matrix, (str, bytes, dict)):
            raise TypeError("maze_matrix must be a numpy.ndarray or a nested list of numbers")
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise TypeError(f"maze_matrix cannot be converted to a numeric array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze_matrix must not be empty")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze_matrix must contain numeric values, got dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if not np.all(np.isin(arr, (0, 1))):
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def is_connected(maze):
    """Return True if all open cells (value 0) form a single 4-connected region.

    A maze without open cells is reported as not connected.
    """
    open_grid = np.asarray(maze) == 0
    total = int(np.count_nonzero(open_grid))
    if total == 0:
        return False
    grid = open_grid.tolist()
    rows = len(grid)
    cols = len(grid[0])
    first = np.argwhere(open_grid)[0]
    start = (int(first[0]), int(first[1]))
    seen = [[False] * cols for _ in range(rows)]
    seen[start[0]][start[1]] = True
    queue = deque([start])
    count = 1
    while queue:
        r, c = queue.popleft()
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] and not seen[nr][nc]:
                seen[nr][nc] = True
                count += 1
                queue.append((nr, nc))
    return count == total


def check_point(maze, point, name="point"):
    """Validate a coordinate against a maze: format, bounds and open cell.

    Returns:
        The point as a [row, col] list of ints.
    """
    point = to_point(point, name)
    rows, cols = maze.shape
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(f"{name} {point} is out of bounds for maze of shape ({rows}, {cols})")
    if maze[r, c] != 0:
        raise ValueError(f"{name} {point} is a wall cell")
    return point


def check_endpoints(maze, start_point, end_point):
    """Validate start and end coordinates; returns (start, end) as [row, col] lists."""
    start = check_point(maze, start_point, "start_point")
    end = check_point(maze, end_point, "end_point")
    return start, end


class MazeValidator:
    """Validates maze matrices and optional endpoints."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze in strict format mode.

        The maze must be a numpy.ndarray with an integer dtype (e.g. uint8),
        2-dimensional, non-empty, containing only 0 (path) and 1 (wall), and
        all open cells must form one connected region.

        Args:
            maze_matrix: Candidate maze.
            start_point: Optional [row, col] start coordinate.
            end_point: Optional [row, col] end coordinate.

        Returns:
            dict with keys:
                valid (bool), errors (list[str]), error_message (str),
                connected (bool or None), shape (list[int] or None).
        """
        format_errors = self._check_format(maze_matrix)
        if format_errors:
            return self._result(False, format_errors, None, None)

        maze = maze_matrix
        shape = [int(maze.shape[0]), int(maze.shape[1])]
        errors = []
        connected = None

        if not np.any(maze == 0):
            errors.append("maze has no open cells (path)")
        else:
            connected = is_connected(maze)
            if not connected:
                errors.append("maze is disconnected: open cells form more than one isolated region")

        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                check_point(maze, point, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        return self._result(not errors, errors, connected, shape)

    @staticmethod
    def _check_format(maze_matrix):
        """Return a list of format error messages (empty if the format is valid)."""
        if maze_matrix is None:
            return ["maze_matrix must not be None"]
        if not isinstance(maze_matrix, np.ndarray):
            return [f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
        if maze_matrix.dtype.kind not in "iu":
            return [f"maze_matrix must have an integer dtype (e.g. uint8), got {maze_matrix.dtype}"]
        if maze_matrix.size == 0:
            return ["maze_matrix must not be empty"]
        if maze_matrix.ndim != 2:
            return [f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"]
        invalid = np.unique(maze_matrix[~np.isin(maze_matrix, (0, 1))])
        if invalid.size > 0:
            return [f"maze_matrix may only contain 0 (path) and 1 (wall); found invalid values "
                    f"{invalid[:5].tolist()}"]
        return []

    @staticmethod
    def _result(valid, errors, connected, shape):
        return {
            "valid": bool(valid),
            "errors": list(errors),
            "error_message": "; ".join(errors),
            "connected": connected,
            "shape": shape,
        }
