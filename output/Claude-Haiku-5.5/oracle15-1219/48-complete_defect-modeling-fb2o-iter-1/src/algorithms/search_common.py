"""Shared helpers for coordinate handling, input checks, search and connectivity."""

import time  # noqa: F401  (kept for consumers that time searches with this module)
from collections import deque

import numpy as np

from config import MAZE_PATH_VALUE, MAZE_WALL_VALUE

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_point(point, name="point"):
    """Convert a coordinate into a tuple (row, column) of Python ints.

    Raises TypeError or ValueError with a descriptive message on bad input.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)):
        raise TypeError(
            f"{name} must be a list [row, column], got {type(point).__name__}"
        )
    if len(point) != 2:
        raise ValueError(
            f"{name} must have exactly 2 elements [row, column], got {len(point)}"
        )
    row, col = point
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
    return (int(row), int(col))


def validate_maze_array(maze_matrix):
    """Return a uint8 copy of a valid maze matrix or raise with a clear message."""
    if isinstance(maze_matrix, np.ndarray):
        maze = maze_matrix
    elif isinstance(maze_matrix, list):
        try:
            maze = np.array(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Maze matrix is malformed: {exc}") from exc
    elif maze_matrix is None:
        raise ValueError("Maze matrix must not be None")
    else:
        raise TypeError(
            "Maze matrix must be a numpy.ndarray or list, "
            f"got {type(maze_matrix).__name__}"
        )
    if maze.size == 0:
        raise ValueError("Maze matrix is empty")
    if maze.ndim != 2:
        raise ValueError(
            f"Maze matrix must be 2-dimensional, got {maze.ndim} dimension(s)"
        )
    if not (np.issubdtype(maze.dtype, np.number) or maze.dtype == np.bool_):
        raise TypeError(
            f"Maze matrix must contain numeric values, got dtype {maze.dtype}"
        )
    invalid = ~np.isin(maze, (MAZE_PATH_VALUE, MAZE_WALL_VALUE))
    if invalid.any():
        bad = np.unique(maze[invalid])[:5].tolist()
        raise ValueError(f"Maze matrix values must be 0 or 1; invalid values: {bad}")
    return maze.astype(np.uint8)


def in_bounds(maze, pos):
    """Return True when pos lies inside the maze matrix."""
    rows, cols = maze.shape
    return 0 <= pos[0] < rows and 0 <= pos[1] < cols


def get_open_neighbors(maze, pos):
    """Return the 4-connected open (value 0) neighbours of pos as tuples."""
    row, col = pos
    rows, cols = maze.shape
    result = []
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == MAZE_PATH_VALUE:
            result.append((n_row, n_col))
    return result


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints; return (maze_uint8, start_tuple, end_tuple)."""
    maze = validate_maze_array(maze_matrix)
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        if not in_bounds(maze, point):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze of shape {maze.shape}"
            )
        if maze[point] != MAZE_PATH_VALUE:
            raise ValueError(f"{name} {list(point)} is a wall cell")
    return maze, start, end


def reconstruct_path(parents, end):
    """Rebuild a path [[row, col], ...] from a parent map ending at end."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def build_search_result(path, explored, elapsed):
    """Assemble the standard search result dictionary."""
    return {
        "found_solution": bool(path),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def reachable(maze, start, end):
    """Return True if end can be reached from start through open cells."""
    if start == end:
        return True
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in get_open_neighbors(maze, node):
            if neighbor == end:
                return True
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return False


def count_open_components(maze):
    """Count the number of 4-connected components of open cells."""
    maze = np.asarray(maze)
    rows, cols = maze.shape
    open_grid = (maze == MAZE_PATH_VALUE).tolist()
    seen = [[False] * cols for _ in range(rows)]
    components = 0
    for r in range(rows):
        for c in range(cols):
            if open_grid[r][c] and not seen[r][c]:
                components += 1
                seen[r][c] = True
                queue = deque([(r, c)])
                while queue:
                    cur_r, cur_c = queue.popleft()
                    for d_row, d_col in NEIGHBOR_OFFSETS:
                        n_r, n_c = cur_r + d_row, cur_c + d_col
                        if (
                            0 <= n_r < rows
                            and 0 <= n_c < cols
                            and open_grid[n_r][n_c]
                            and not seen[n_r][n_c]
                        ):
                            seen[n_r][n_c] = True
                            queue.append((n_r, n_c))
    return components
