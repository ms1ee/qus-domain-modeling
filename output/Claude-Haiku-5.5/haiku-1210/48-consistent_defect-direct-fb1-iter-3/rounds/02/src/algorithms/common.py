"""Shared helpers used by generators, solvers, validators and analyzers."""

import numbers
from collections import deque

import numpy as np

from config import CONFIG, DIRECTIONS


def is_integer(value):
    """Return True for Python or numpy integers (booleans are excluded)."""
    return isinstance(value, numbers.Integral) and not isinstance(value, (bool, np.bool_))


def validate_size(size):
    """Validate a maze size and return it as a (rows, cols) tuple of ints."""
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if is_integer(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple)) and len(size) == 2 and all(is_integer(v) for v in size):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair of integers")

    min_size = int(CONFIG.get("min_maze_size", 3))
    max_size = int(CONFIG.get("max_maze_size", 2001))
    if rows < min_size or cols < min_size:
        raise ValueError(
            f"maze size must be at least {min_size} in each dimension "
            f"(negative or too small sizes are not allowed), got {rows}x{cols}"
        )
    if rows > max_size or cols > max_size:
        raise ValueError(f"maze size must not exceed {max_size} in each dimension, got {rows}x{cols}")
    return rows, cols


def as_maze_array(maze_matrix, name="maze_matrix"):
    """Convert input into a 2-D integer/bool numpy array or raise a descriptive error."""
    if maze_matrix is None:
        raise ValueError(f"{name} is None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    elif isinstance(maze_matrix, (list, tuple)):
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise TypeError(f"{name} could not be converted to a numeric array: {exc}") from exc
    else:
        raise TypeError(f"{name} must be a numpy.ndarray or list, got {type(maze_matrix).__name__}")

    if arr.size == 0:
        raise ValueError(f"{name} is empty")
    if arr.ndim != 2:
        raise ValueError(f"{name} must be 2-dimensional, got shape {arr.shape}")
    if arr.dtype != np.bool_ and not np.issubdtype(arr.dtype, np.integer):
        raise TypeError(f"{name} must contain integer values (or bool), got dtype {arr.dtype}")
    return arr


def to_point(point, name="point"):
    """Convert a [row, column] pair into a tuple of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair, got {point!r}")
    if not all(is_integer(v) for v in point):
        raise TypeError(f"{name} coordinates must be integers, got {point!r}")
    return int(point[0]), int(point[1])


def check_point(maze, point, name="point"):
    """Validate that a point lies inside the maze and is an open cell."""
    r, c = to_point(point, name)
    if not (0 <= r < maze.shape[0] and 0 <= c < maze.shape[1]):
        raise ValueError(f"{name} {[r, c]} is out of bounds for maze shape {maze.shape}")
    if maze[r, c] == 0:
        raise ValueError(f"{name} {[r, c]} is a wall (value 0)")
    return r, c


def check_endpoints(maze, start_point, end_point):
    """Validate start and end points of a maze."""
    return check_point(maze, start_point, "start_point"), check_point(maze, end_point, "end_point")


def open_neighbors(maze, point):
    """Yield the open (non-zero) 4-connected neighbours of a point."""
    r, c = point
    rows, cols = maze.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] != 0:
            yield (nr, nc)


def to_coordinate_list(points):
    """Convert an iterable of points into a list of [row, column] lists."""
    return [[int(r), int(c)] for r, c in points]


def build_result(found, path, explored, search_time):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": to_coordinate_list(path),
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
    }


def reconstruct_path(parent, end):
    """Rebuild a start-to-end path from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def bfs_distances(maze, start):
    """Return a dictionary mapping each reachable open cell to its step distance from start."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def count_open_components(maze):
    """Count connected components of open cells."""
    open_mask = maze != 0
    seen = np.zeros(open_mask.shape, dtype=bool)
    count = 0
    for r, c in zip(*np.nonzero(open_mask)):
        if seen[r, c]:
            continue
        count += 1
        for node in bfs_distances(maze, (int(r), int(c))):
            seen[node] = True
    return count


def lattice_counts(rows, cols, offset):
    """Return the number of lattice cells along each axis for the given offset."""
    return len(range(offset, rows, 2)), len(range(offset, cols, 2))


def cell_to_position(cell, offset):
    """Map a lattice cell index (i, j) to its matrix position."""
    return offset + 2 * cell[0], offset + 2 * cell[1]


def resolve_cell_start(start_point, rows, cols, offset, default, n_r, n_c):
    """Validate a start point in matrix coordinates and snap it to a lattice cell index."""
    point = to_point(default if start_point is None else start_point, "start_point")
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(f"start_point {[r, c]} is out of bounds for maze size ({rows}, {cols})")
    ci = min(max((r - offset) // 2, 0), n_r - 1)
    cj = min(max((c - offset) // 2, 0), n_c - 1)
    return ci, cj


def farthest_cell(depth):
    """Return the lattice cell with maximum tree depth (first occurrence in row-major order)."""
    idx = np.unravel_index(int(np.argmax(depth)), depth.shape)
    return int(idx[0]), int(idx[1])
