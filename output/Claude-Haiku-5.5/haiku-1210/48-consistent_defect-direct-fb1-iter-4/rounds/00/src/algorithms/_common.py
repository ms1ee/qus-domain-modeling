"""Shared helper functions for generators, solvers, validators and analysis tools."""

from collections import deque

import numpy as np

from config import PATH_VALUE, WALL_VALUE, DIRECTIONS, MAX_MAZE_CELLS


def _is_int(value):
    """Return True for Python or NumPy integers, excluding booleans."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def normalize_name(name):
    """Normalize an algorithm name, e.g. 'A*' -> 'astar', 'BFS' -> 'bfs'."""
    if not isinstance(name, str):
        raise ValueError("algorithm name must be a string")
    return (
        name.strip().lower().replace("*", "star")
        .replace("-", "").replace("_", "").replace(" ", "")
    )


def normalize_size(size):
    """Convert an int or [rows, cols] pair into a validated (rows, cols) tuple."""
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError("maze size must be an integer or a [rows, cols] pair")
        rows, cols = size[0], size[1]
    else:
        rows = cols = size
    if not _is_int(rows) or not _is_int(cols):
        raise ValueError("maze size must contain integers")
    rows, cols = int(rows), int(cols)
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    if rows * cols > MAX_MAZE_CELLS:
        raise ValueError(f"maze size {rows}x{cols} exceeds the limit of {MAX_MAZE_CELLS} cells")
    return rows, cols


def normalize_point(point, shape, name="point"):
    """Validate a [row, col] coordinate against a maze shape and return a tuple."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if not isinstance(point, (list, tuple, np.ndarray)) or len(point) != 2:
        raise ValueError(f"{name} must be a coordinate pair [row, col]")
    row, col = point[0], point[1]
    if not _is_int(row) or not _is_int(col):
        raise ValueError(f"{name} coordinates must be integers, got {point!r}")
    row, col = int(row), int(col)
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(f"{name} {[row, col]} is out of bounds for maze shape {shape}")
    return row, col


def snap_to_lattice(point):
    """Snap a coordinate down to the nearest even (lattice node) coordinate."""
    row, col = point
    return row - row % 2, col - col % 2


def neighbours(row, col, rows, cols):
    """Yield in-bounds 4-neighbours of a cell."""
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            yield n_row, n_col


def manhattan(a, b):
    """Manhattan distance between two (row, col) tuples."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def as_numeric_maze(maze_matrix):
    """Convert input to a 2D numeric NumPy array with values 0/1, raising ValueError otherwise."""
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    try:
        maze = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if maze.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got shape {maze.shape}")
    if maze.dtype.kind not in "iuf":
        raise ValueError(f"maze_matrix must contain numeric values, got dtype {maze.dtype}")
    if not np.isin(maze, (PATH_VALUE, WALL_VALUE)).all():
        raise ValueError("maze_matrix may only contain the values 0 (path) and 1 (wall)")
    return maze


def open_grid(maze):
    """Return a nested list of booleans where True marks a passable cell."""
    return (np.asarray(maze) == PATH_VALUE).tolist()


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (maze, start_tuple, end_tuple)."""
    maze = as_numeric_maze(maze_matrix)
    start = normalize_point(start_point, maze.shape, "start_point")
    end = normalize_point(end_point, maze.shape, "end_point")
    if maze[start] != PATH_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall cell")
    if maze[end] != PATH_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall cell")
    return maze, start, end


def bfs_distances(grid, start):
    """Breadth-first distances from start over passable cells of a boolean grid."""
    rows, cols = len(grid), len(grid[0])
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbours(node[0], node[1], rows, cols):
            if grid[nb[0]][nb[1]] and nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def farthest_cell(grid, start):
    """Return (farthest reachable cell from start, distance dictionary)."""
    dist = bfs_distances(grid, start)
    far = max(dist, key=lambda node: (dist[node], node))
    return far, dist


def reconstruct_path(parent, end):
    """Rebuild the start-to-end path from a parent map (start maps to None)."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def to_coord_list(points):
    """Convert an iterable of (row, col) pairs to a list of [int, int] lists."""
    return [[int(p[0]), int(p[1])] for p in points]


def build_result(found, parent, start, end, visit_order, search_time):
    """Assemble the standard solver result dictionary."""
    path = reconstruct_path(parent, end) if found else []
    return {
        "found_solution": bool(found),
        "path": to_coord_list(path),
        "visit_order": to_coord_list(visit_order),
        "explored_nodes_count": len(visit_order),
        "path_length": (len(path) - 1) if found else 0,
        "search_time": float(search_time),
    }
