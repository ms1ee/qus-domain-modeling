"""Maze format validation, connectivity checks and shared grid helpers.

Maze encoding: a 2-D integer numpy array where 0 is an open path cell and
1 is a wall. Coordinates are always [row, column].
"""

from collections import deque

import numpy as np

from config import PATH, WALL

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_maze_array(maze_matrix):
    """Convert input into a validated uint8 maze array.

    Raises:
        ValueError: With a descriptive message when the input is not a valid maze.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy may raise several error types for ragged input
        raise ValueError(f"maze matrix cannot be converted to a numpy array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "iu":
        raise ValueError(
            f"maze matrix must contain integer values (0 and 1), got dtype {arr.dtype}"
        )
    if not np.all((arr == PATH) | (arr == WALL)):
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall) values")
    rows, cols = arr.shape
    if rows < 3 or cols < 3:
        raise ValueError(f"maze must be at least 3x3, got {rows}x{cols}")
    return arr.astype(np.uint8)


def parse_point(point, name="point"):
    """Parse a [row, column] coordinate into a tuple of Python ints.

    Raises:
        ValueError: If the point is not a 2-element list/tuple/array of integers.
    """
    if isinstance(point, np.ndarray):
        if point.ndim != 1:
            raise ValueError(f"{name} must be one-dimensional with 2 coordinates, got shape {point.shape}")
        values = point.tolist()
    elif isinstance(point, (list, tuple)):
        values = list(point)
    else:
        raise ValueError(
            f"{name} must be a list, tuple or numpy array [row, column], got {type(point).__name__}"
        )
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly 2 coordinates [row, column], got {len(values)}")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        result.append(int(value))
    return (result[0], result[1])


def bfs_distances(maze, start):
    """Return a dict mapping every open cell reachable from start to its BFS distance."""
    rows, cols = maze.shape
    dist = {start: 0}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH and (nr, nc) not in dist:
                dist[(nr, nc)] = dist[(r, c)] + 1
                queue.append((nr, nc))
    return dist


def count_open_regions(maze):
    """Count the number of connected open regions in a maze."""
    rows, cols = maze.shape
    visited = np.zeros((rows, cols), dtype=bool)
    regions = 0
    for r, c in np.argwhere(maze == PATH):
        r, c = int(r), int(c)
        if visited[r, c]:
            continue
        regions += 1
        visited[r, c] = True
        queue = deque([(r, c)])
        while queue:
            cr, cc = queue.popleft()
            for dr, dc in DIRECTIONS:
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH and not visited[nr, nc]:
                    visited[nr, nc] = True
                    queue.append((nr, nc))
    return regions


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Args:
            maze_matrix: Maze matrix (integer dtype, 0 = path, 1 = wall).
            start_point: Optional [row, column] start coordinate.
            end_point: Optional [row, column] end coordinate.

        Returns:
            dict: Keys 'valid' (bool), 'errors' (list[str]), 'error' (first
            error message or None), 'message' (str), 'info' (dict).
        """
        try:
            maze = to_maze_array(maze_matrix)
        except ValueError as exc:
            return self._result(False, [str(exc)], {})

        rows, cols = maze.shape
        open_cells = int(np.count_nonzero(maze == PATH))
        info = {
            "shape": [rows, cols],
            "open_cells": open_cells,
            "wall_cells": int(maze.size - open_cells),
        }
        errors = []
        if open_cells == 0:
            errors.append("maze contains no open (path) cells")

        start = None
        end = None
        for name, value in (("start_point", start_point), ("end_point", end_point)):
            if value is None:
                continue
            try:
                node = parse_point(value, name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not (0 <= node[0] < rows and 0 <= node[1] < cols):
                errors.append(f"{name} {list(node)} is out of bounds for maze of shape {rows}x{cols}")
                continue
            if maze[node[0], node[1]] == WALL:
                errors.append(f"{name} {list(node)} is a wall cell")
                continue
            if name == "start_point":
                start = node
            else:
                end = node

        regions = count_open_regions(maze)
        info["open_regions"] = regions
        if open_cells > 0 and regions > 1:
            errors.append(f"maze is disconnected: found {regions} separate open regions")
        if start is not None and end is not None:
            if end not in bfs_distances(maze, start):
                errors.append(f"end_point {list(end)} is not reachable from start_point {list(start)}")

        return self._result(not errors, errors, info)

    @staticmethod
    def _result(valid, errors, info):
        return {
            "valid": bool(valid),
            "errors": list(errors),
            "error": None if valid or not errors else errors[0],
            "message": "Maze is valid" if valid else "; ".join(errors),
            "info": info,
        }
