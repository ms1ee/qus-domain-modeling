"""Maze validation helpers and the MazeValidator class.

Coordinates are always [row, column]. Maze matrices contain only
0 (open path) and 1 (wall) and must use a numeric dtype.
"""

from collections import deque

import numpy as np

from config import PATH, WALL

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_point(point, name="point"):
    """Convert a [row, column] value to a tuple of Python ints.

    Raises:
        TypeError: If the point is None, not a 2-element sequence, or non-integer.
    """
    if point is None:
        raise TypeError(f"{name} must not be None; expected [row, column]")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] list or tuple of length 2, got {point!r}")
    row, col = point
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {point!r}")
    return int(row), int(col)


def normalize_maze(maze_matrix):
    """Validate maze matrix format and value range; return a uint8 copy.

    Raises:
        TypeError: Format error - input is not an array-like object, or its
            data type is not numeric (boolean, string, object, etc. are rejected).
        ValueError: Format error - matrix is empty, not 2-dimensional, or its
            value range contains values other than 0 and 1.
    """
    if maze_matrix is None:
        raise TypeError("format error: maze matrix must not be None")
    if isinstance(maze_matrix, list):
        try:
            maze_matrix = np.array(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise TypeError(f"format error: maze matrix list cannot be converted to a numeric array: {exc}") from exc
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            f"format error: maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("format error: maze matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"format error: maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
        )
    dtype = maze_matrix.dtype
    if np.issubdtype(dtype, np.bool_):
        raise TypeError(
            "format error: maze matrix has boolean dtype; a numeric dtype with values 0 and 1 is required"
        )
    if not np.issubdtype(dtype, np.number):
        raise TypeError(f"format error: maze matrix must contain numeric values, got non-numeric dtype {dtype}")
    if not np.all(np.isin(maze_matrix, [PATH, WALL])):
        raise ValueError(
            "format error: maze matrix value range invalid; values must be only 0 (path) or 1 (wall)"
        )
    return maze_matrix.astype(np.uint8)


def validate_open_point(maze, point, name="point"):
    """Check that point is inside the maze and on an open cell; return (row, col).

    Raises:
        TypeError: If the coordinate format is invalid.
        ValueError: If the point is out of bounds or on a wall.
    """
    row, col = to_point(point, name)
    height, width = maze.shape
    if not (0 <= row < height and 0 <= col < width):
        raise ValueError(f"{name} [{row}, {col}] is out of bounds for a maze of size {height}x{width}")
    if int(maze[row, col]) != PATH:
        raise ValueError(f"{name} [{row}, {col}] is a wall cell")
    return row, col


def get_open_neighbors(grid, point):
    """Return the open 4-neighbours of point. grid may be a nested list or ndarray."""
    row, col = point
    height = len(grid)
    width = len(grid[0])
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and grid[n_row][n_col] == PATH:
            result.append((n_row, n_col))
    return result


def bfs_distances(maze, start):
    """Return a dict mapping every open cell reachable from start to its step distance."""
    grid = maze.tolist()
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in get_open_neighbors(grid, node):
            if neighbor not in dist:
                dist[neighbor] = dist[node] + 1
                queue.append(neighbor)
    return dist


def count_components(maze):
    """Count the connected regions of open cells in a normalized maze."""
    grid = maze.tolist()
    height, width = maze.shape
    seen = set()
    count = 0
    for row in range(height):
        for col in range(width):
            if grid[row][col] == PATH and (row, col) not in seen:
                count += 1
                seen.add((row, col))
                queue = deque([(row, col)])
                while queue:
                    node = queue.popleft()
                    for neighbor in get_open_neighbors(grid, node):
                        if neighbor not in seen:
                            seen.add(neighbor)
                            queue.append(neighbor)
    return count


class MazeValidator:
    """Validates maze matrices (format and value range) and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Format errors (shape, dtype, value range) always make the result invalid.
        Start/end points, when given, must lie on open cells inside the maze and
        the end must be reachable from the start. Global connectivity information
        (number of open regions, absence of open cells) is reported as warnings.

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: Optional [row, column] starting point.
            end_point: Optional [row, column] ending point.

        Returns:
            dict with keys:
                valid (bool), error (str or None), message (str), errors (list[str]),
                warnings (list[str]), info (dict).
        """
        errors = []
        warnings = []
        info = {}
        try:
            maze = normalize_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._result(False, [str(exc)], warnings, info)

        info["shape"] = [int(maze.shape[0]), int(maze.shape[1])]
        open_count = int(np.count_nonzero(maze == PATH))
        info["open_cells"] = open_count
        info["wall_cells"] = int(maze.size - open_count)

        start = None
        end = None
        if start_point is not None:
            try:
                start = validate_open_point(maze, start_point, "start_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = validate_open_point(maze, end_point, "end_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        if open_count == 0:
            warnings.append("maze contains no open (0) cells")
        else:
            regions = count_components(maze)
            info["connected_regions"] = regions
            if regions > 1:
                warnings.append(f"maze has {regions} separate open regions")

        if start is not None and end is not None:
            reachable = bfs_distances(maze, start)
            if end not in reachable:
                errors.append(f"end point {list(end)} is not reachable from start point {list(start)}")
            else:
                info["shortest_path_length"] = reachable[end]

        return self._result(not errors, errors, warnings, info)

    @staticmethod
    def _result(valid, errors, warnings, info):
        error_text = "; ".join(errors) if errors else None
        return {
            "valid": bool(valid),
            "error": error_text,
            "message": error_text if error_text else "maze is valid",
            "errors": list(errors),
            "warnings": list(warnings),
            "info": info,
        }
