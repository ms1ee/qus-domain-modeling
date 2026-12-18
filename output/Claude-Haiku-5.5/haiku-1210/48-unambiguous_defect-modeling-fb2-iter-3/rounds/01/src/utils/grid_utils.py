"""Shared grid helpers used by generators, solvers, validators and analysis.

Coordinate convention: every coordinate is a [row, column] pair.
Maze convention: 0 is an open path cell, 1 is a wall cell.
"""

import numbers
from collections import deque

import numpy as np

from config import PATH_VALUE, WALL_VALUE

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_point(point, name="point"):
    """Convert a [row, column] coordinate into a list of Python ints.

    Raises:
        TypeError: If the point is not a list/tuple/ndarray or contains non-integers.
        ValueError: If the point does not contain exactly two values.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)):
        raise TypeError(
            f"{name} must be a [row, column] list or tuple, got {type(point).__name__}"
        )
    if len(point) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(point)}")
    row, col = point
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
    return [int(row), int(col)]


def validate_size(size):
    """Validate a maze size (number of cells per side).

    Returns:
        int: The validated size.

    Raises:
        TypeError: If size is not an integer.
        ValueError: If size is not positive.
    """
    if isinstance(size, bool) or not isinstance(size, numbers.Integral):
        raise TypeError(f"size must be an integer number of cells, got {type(size).__name__}")
    if size < 1:
        raise ValueError(f"size must be a positive integer, got {size}")
    return int(size)


def validate_cell_point(point, cells, name="start_point"):
    """Validate a cell-grid coordinate against a cells x cells grid."""
    p = normalize_point(point, name)
    if not (0 <= p[0] < cells and 0 <= p[1] < cells):
        raise ValueError(f"{name} {p} is out of bounds for a {cells}x{cells} cell grid")
    return p


def check_point_in_maze(point, shape, name="point"):
    """Raise ValueError if point lies outside a maze of the given shape."""
    r, c = point
    if not (0 <= r < shape[0] and 0 <= c < shape[1]):
        raise ValueError(f"{name} {list(point)} is out of bounds for maze of shape {tuple(shape)}")


def check_search_inputs(maze_matrix, start_point, end_point):
    """Validate inputs for pathfinding and return (maze_ndarray, start, end).

    Raises:
        TypeError: For non-numeric matrices or malformed coordinate types.
        ValueError: For empty, non-2D, invalid-valued matrices or out-of-bounds/wall points.
    """
    try:
        maze = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze matrix is malformed: {exc}") from exc
    if maze.size == 0:
        raise ValueError("maze matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {maze.ndim} dimensions")
    if maze.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must contain numeric values, got dtype {maze.dtype}")
    if not np.isin(maze, (0, 1)).all():
        raise ValueError("maze matrix values must be 0 (path) or 1 (wall)")
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    check_point_in_maze(start, maze.shape, "start_point")
    check_point_in_maze(end, maze.shape, "end_point")
    if maze[start[0], start[1]] != PATH_VALUE:
        raise ValueError(f"start_point {start} is a wall cell")
    if maze[end[0], end[1]] != PATH_VALUE:
        raise ValueError(f"end_point {end} is a wall cell")
    return maze, start, end


def open_neighbors(maze, r, c):
    """Return 4-connected open neighbours of (r, c) as a list of (row, col) tuples."""
    rows, cols = maze.shape
    result = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH_VALUE:
            result.append((nr, nc))
    return result


def bfs_distances(maze, start):
    """Return an int64 matrix of BFS step distances from start (-1 when unreachable)."""
    dist = np.full(maze.shape, -1, dtype=np.int64)
    sr, sc = int(start[0]), int(start[1])
    dist[sr, sc] = 0
    queue = deque([(sr, sc)])
    while queue:
        r, c = queue.popleft()
        for nr, nc in open_neighbors(maze, r, c):
            if dist[nr, nc] < 0:
                dist[nr, nc] = dist[r, c] + 1
                queue.append((nr, nc))
    return dist


def find_farthest_open_cell(maze, start):
    """Return the [row, col] of the open cell farthest (in steps) from start."""
    dist = bfs_distances(maze, start)
    idx = int(np.argmax(dist))
    r, c = np.unravel_index(idx, dist.shape)
    return [int(r), int(c)]


def open_cell_count(maze):
    """Return the number of open path cells."""
    return int(np.count_nonzero(np.asarray(maze) == PATH_VALUE))


def is_connected(maze):
    """Return True if there is at least one open cell and all open cells are mutually reachable."""
    maze = np.asarray(maze)
    open_mask = maze == PATH_VALUE
    total = int(np.count_nonzero(open_mask))
    if total == 0:
        return False
    first = np.argwhere(open_mask)[0]
    dist = bfs_distances(maze, (int(first[0]), int(first[1])))
    reached = int(np.count_nonzero((dist >= 0) & open_mask))
    return reached == total


def reconstruct_path(parent, start, end):
    """Rebuild a [row, col] path list from a parent mapping."""
    start = (int(start[0]), int(start[1]))
    node = (int(end[0]), int(end[1]))
    path = [node]
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return [[int(r), int(c)] for r, c in path]


def build_search_result(found, path, explored, search_time, error=None):
    """Create the standard pathfinding result dictionary.

    path_length is the number of steps (len(path) - 1), or 0 when no path exists.
    """
    path = list(path) if path else []
    length = len(path) - 1 if path else 0
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": int(length),
        "search_time": float(search_time),
        "error": error,
    }
