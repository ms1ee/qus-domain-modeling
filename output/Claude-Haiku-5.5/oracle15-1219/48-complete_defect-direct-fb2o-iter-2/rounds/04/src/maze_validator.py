"""Maze validation utilities.

Provides format checks (dimensions, dtype, value range), coordinate checks,
and connectivity checks (flood fill) for maze matrices.

``validate()`` decides format validity: the matrix must be a non-empty 2-D
array with dtype uint8 whose values are 0 (open) or 1 (wall), and any supplied
endpoints must be in bounds and on open cells. Connectivity is reported
separately through the ``connected`` key and a warning, so a well-formed but
disconnected maze (such as evaluation/inputs/disconnected_maze.npy) is still
a valid format.
"""

from collections import deque

import numpy as np

from config import DIRECTIONS, PATH


def check_matrix(maze_matrix):
    """Check a maze matrix and return a list of error messages (empty if valid).

    Accepts a numpy.ndarray or a list/tuple that converts to a numeric 2-D array.
    Values must be 0 (open) or 1 (wall).
    """
    if maze_matrix is None:
        return ["maze matrix must not be None"]
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    elif isinstance(maze_matrix, (list, tuple)):
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            return [f"maze matrix could not be converted to a numeric array: {exc}"]
    else:
        return [f"maze matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}"]
    if arr.size == 0:
        return ["maze matrix is empty"]
    if arr.ndim != 2:
        return [f"maze matrix must be 2-D, got {arr.ndim}-D array"]
    if arr.dtype.kind not in "biuf":
        return [f"maze matrix must contain numeric values, got dtype {arr.dtype}"]
    values = np.unique(arr)
    invalid = [v.item() for v in values if v.item() not in (0, 1)]
    if invalid:
        return [
            "maze values must be 0 (open) or 1 (wall); "
            f"found invalid values {invalid[:5]}"
        ]
    return []


def check_matrix_format(maze_matrix):
    """Return format errors for the PRD maze format (dtype uint8, values 0/1).

    Assumes check_matrix() already passed.
    """
    arr = np.asarray(maze_matrix)
    if arr.dtype != np.uint8:
        return [f"maze matrix dtype must be uint8, got {arr.dtype}"]
    return []


def parse_coordinate(point, name="point"):
    """Parse a [row, column] coordinate.

    Returns:
        (coordinate_tuple, None) on success, or (None, error_message) on failure.
    """
    if point is None:
        return None, f"{name} must not be None"
    if isinstance(point, (str, bytes, dict)):
        return None, f"{name} must be a sequence [row, column]"
    try:
        items = list(point)
    except TypeError:
        return None, f"{name} must be a sequence [row, column], got {type(point).__name__}"
    if len(items) != 2:
        return None, f"{name} must have exactly 2 elements [row, column], got {len(items)}"
    values = []
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            return None, f"{name} coordinates must be integers, got {type(value).__name__}"
        values.append(int(value))
    return (values[0], values[1]), None


def check_point(maze, point, name="point"):
    """Check that a coordinate is inside the maze and on an open cell.

    Returns:
        (coordinate_tuple, None) on success, or (None, error_message) on failure.
    """
    coord, error = parse_coordinate(point, name)
    if error is not None:
        return None, error
    rows, cols = maze.shape
    r, c = coord
    if not (0 <= r < rows and 0 <= c < cols):
        return None, (
            f"{name} {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
        )
    if maze[r, c] != PATH:
        return None, f"{name} {[r, c]} is on a wall cell"
    return coord, None


def flood_fill(maze, start):
    """Return the set of open cells reachable from start (4-connectivity)."""
    mask = np.asarray(maze) == PATH
    rows, cols = mask.shape
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and mask[nr, nc] and (nr, nc) not in seen:
                seen.add((nr, nc))
                queue.append((nr, nc))
    return seen


def is_fully_connected(maze):
    """Return True if all open cells form a single connected region."""
    mask = np.asarray(maze) == PATH
    open_count = int(mask.sum())
    if open_count == 0:
        return False
    first = np.argwhere(mask)[0]
    start = (int(first[0]), int(first[1]))
    return len(flood_fill(maze, start)) == open_count


class MazeValidator:
    """Validates maze matrices, endpoints, and connectivity."""

    def check_matrix(self, maze_matrix):
        """Return a list of matrix format errors (empty if valid)."""
        return check_matrix(maze_matrix)

    def check_point(self, maze, point, name="point"):
        """Return (coordinate, error) for a point on the given maze."""
        return check_point(maze, point, name)

    def is_connected(self, maze, start, end):
        """Return True if end is reachable from start through open cells."""
        maze = np.asarray(maze)
        start_coord, error = check_point(maze, start, "start_point")
        if error is not None:
            return False
        end_coord, error = check_point(maze, end, "end_point")
        if error is not None:
            return False
        return end_coord in flood_fill(maze, start_coord)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate maze format and optional endpoints.

        Format (2-D, non-empty, dtype uint8, values 0/1) and endpoint placement
        determine ``valid``. Connectivity is reported through ``connected`` and
        a warning, not as a format error.

        Returns a dict with keys:
            success (bool, same as valid), valid (bool), errors (list[str]),
            error (str or None), warnings (list[str]), connected (bool or None).
        """
        errors = check_matrix(maze_matrix)
        warnings = []
        connected = None

        if not errors:
            maze = np.asarray(maze_matrix)
            errors.extend(check_matrix_format(maze))
            start = None
            end = None
            if not errors and start_point is not None:
                start, error = check_point(maze, start_point, "start_point")
                if error is not None:
                    errors.append(error)
            if not errors and end_point is not None:
                end, error = check_point(maze, end_point, "end_point")
                if error is not None:
                    errors.append(error)

            if not errors:
                if start is not None and end is not None:
                    connected = end in flood_fill(maze, start)
                    if not connected:
                        warnings.append(
                            "end_point is unreachable from start_point (maze is disconnected)"
                        )
                else:
                    connected = is_fully_connected(maze)
                    if not connected:
                        warnings.append("maze has disconnected open regions")

        valid = not errors
        return {
            "success": valid,
            "valid": valid,
            "errors": errors,
            "error": "; ".join(errors) if errors else None,
            "warnings": warnings,
            "connected": connected,
        }
