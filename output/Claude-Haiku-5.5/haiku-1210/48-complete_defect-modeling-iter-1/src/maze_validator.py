"""Maze matrix validation and shared grid helpers.

Conventions used across the project:
    * A maze matrix is a 2-D numpy array of dtype uint8 with values 0 (open) and 1 (wall).
    * Coordinates are [row, column] pairs.
"""

from collections import deque

import numpy as np

OPEN_VALUE = 0
WALL_VALUE = 1
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def in_bounds(cell, shape):
    """Return True if the (row, column) cell lies inside a grid of the given shape."""
    row, col = cell
    return 0 <= row < shape[0] and 0 <= col < shape[1]


def open_neighbors(maze, cell):
    """Return the 4-connected open neighbours of a cell as (row, column) tuples."""
    result = []
    for d_row, d_col in NEIGHBOR_OFFSETS:
        neighbor = (cell[0] + d_row, cell[1] + d_col)
        if in_bounds(neighbor, maze.shape) and maze[neighbor] == OPEN_VALUE:
            result.append(neighbor)
    return result


def reachable_cells(maze, start):
    """Return the set of open cells reachable from start (flood fill)."""
    seen = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbor in open_neighbors(maze, current):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return seen


def count_open_components(maze):
    """Count the number of 4-connected components formed by open cells."""
    rows, cols = maze.shape
    seen = np.zeros(maze.shape, dtype=bool)
    components = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == OPEN_VALUE and not seen[row, col]:
                components += 1
                seen[row, col] = True
                stack = [(row, col)]
                while stack:
                    current = stack.pop()
                    for neighbor in open_neighbors(maze, current):
                        if not seen[neighbor]:
                            seen[neighbor] = True
                            stack.append(neighbor)
    return components


def parse_coordinate(value, name="coordinate"):
    """Convert a [row, column] value into a tuple of Python ints.

    Raises:
        ValueError: if the value is not a pair of integers.
    """
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {value!r}")
    parsed = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            raise ValueError(f"{name} must contain integers, got {item!r}")
        parsed.append(int(item))
    return (parsed[0], parsed[1])


def normalize_matrix(maze_matrix):
    """Check that a maze matrix is a non-empty, 2-D, numeric array with values 0/1.

    Returns:
        (matrix, errors): matrix is a uint8 numpy array when valid, otherwise None;
        errors is a list of human readable error strings (empty when valid).
    """
    if maze_matrix is None:
        return None, ["maze matrix is None"]
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - numpy may raise many error types
        return None, [f"maze matrix cannot be converted to an array: {exc}"]

    if arr.size == 0:
        return None, ["maze matrix is empty"]

    is_numeric = np.issubdtype(arr.dtype, np.number) or np.issubdtype(arr.dtype, np.bool_)
    if not is_numeric:
        return None, [f"maze matrix must contain numeric values, got dtype {arr.dtype}"]

    if arr.ndim != 2:
        return None, [f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)"]

    invalid_mask = ~np.isin(arr, [0, 1])
    if np.any(invalid_mask):
        invalid_values = np.unique(arr[invalid_mask])[:5].tolist()
        return None, [
            "maze values must be 0 (open) or 1 (wall); "
            f"found invalid value(s): {invalid_values}"
        ]

    return arr.astype(np.uint8), []


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def __init__(self, strict_mode=False):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None, check_connectivity=True):
        """Validate a maze and optional endpoints.

        Args:
            maze_matrix: maze matrix to validate.
            start_point: optional [row, column] start coordinate.
            end_point: optional [row, column] end coordinate.
            check_connectivity: when True and both endpoints are valid, verify
                that the end is reachable from the start.

        Returns:
            dict with keys:
                valid (bool), errors (list[str]), warnings (list[str]), message (str)
        """
        errors = []
        warnings = []

        arr, matrix_errors = normalize_matrix(maze_matrix)
        errors.extend(matrix_errors)

        start_cell = None
        end_cell = None
        if arr is not None:
            if self.strict_mode:
                border_open = (
                    np.any(arr[0, :] == OPEN_VALUE)
                    or np.any(arr[-1, :] == OPEN_VALUE)
                    or np.any(arr[:, 0] == OPEN_VALUE)
                    or np.any(arr[:, -1] == OPEN_VALUE)
                )
                if border_open:
                    errors.append("strict mode: the outer border of the maze must consist of walls")

            for label, value in (("start_point", start_point), ("end_point", end_point)):
                if value is None:
                    continue
                try:
                    cell = parse_coordinate(value, label)
                except ValueError as exc:
                    errors.append(str(exc))
                    continue
                if not in_bounds(cell, arr.shape):
                    errors.append(
                        f"{label} {list(cell)} is out of bounds for maze of shape {arr.shape}"
                    )
                    continue
                if arr[cell] != OPEN_VALUE:
                    errors.append(f"{label} {list(cell)} is a wall cell")
                    continue
                if label == "start_point":
                    start_cell = cell
                else:
                    end_cell = cell

            if check_connectivity and start_cell is not None and end_cell is not None and not errors:
                if end_cell not in reachable_cells(arr, start_cell):
                    errors.append(
                        "no path exists between start_point and end_point: maze is disconnected"
                    )

        valid = not errors
        message = "Maze is valid" if valid else "; ".join(errors)
        return {"valid": valid, "errors": errors, "warnings": warnings, "message": message}
