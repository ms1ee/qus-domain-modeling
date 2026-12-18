"""Shared helper functions for maze generation, solving and validation."""

import re
from collections import deque

import numpy as np

from config import NEIGHBOR_OFFSETS, PATH_VALUE


def normalize_name(name, supported, kind):
    """Normalize an algorithm name (case/spacing/'A*' insensitive) and check it is supported."""
    if not isinstance(name, str):
        raise TypeError(f"{kind} name must be a string, got {type(name).__name__}")
    key = name.strip().lower().replace("*", "star")
    key = re.sub(r"[\s_\-]", "", key)
    if key not in supported:
        raise ValueError(f"unsupported {kind} '{name}'; choose from {', '.join(supported)}")
    return key


def coerce_point(point, name="point"):
    """Convert a [row, column] coordinate into a tuple of python ints."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a coordinate pair [row, column], got {point!r}")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {point!r}")
        values.append(int(value))
    return values[0], values[1]


def resolve_size(size):
    """Return (height, width) for an int or a [height, width] pair; reject invalid sizes."""
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if isinstance(size, bool):
        raise TypeError("size must be an int or a pair [height, width]")
    if isinstance(size, (int, np.integer)):
        height = width = int(size)
    elif isinstance(size, (list, tuple)) and len(size) == 2:
        height, width = coerce_point(size, "size")
    else:
        raise TypeError("size must be an int or a pair [height, width]")
    if height <= 0 or width <= 0:
        raise ValueError(f"maze size must be positive, got {size!r}")
    return height, width


def check_maze_matrix(maze_matrix):
    """Raise a descriptive exception if the maze matrix is not a valid 0/1 numeric 2-D array."""
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-D, got {maze_matrix.ndim}-D array")
    if not (np.issubdtype(maze_matrix.dtype, np.integer) or maze_matrix.dtype == np.bool_):
        raise TypeError(f"maze_matrix must have an integer dtype, got {maze_matrix.dtype}")
    if np.any((maze_matrix != 0) & (maze_matrix != 1)):
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall)")
    return maze_matrix


def _check_point(maze, point, name):
    row, col = coerce_point(point, name)
    rows, cols = maze.shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(f"{name} {[row, col]} is out of bounds for maze of shape {rows}x{cols}")
    if int(maze[row, col]) != PATH_VALUE:
        raise ValueError(f"{name} {[row, col]} is a wall")
    return row, col


def validate_endpoints(maze, start_point, end_point):
    """Return validated (start, end) tuples for a maze, raising ValueError when invalid."""
    start = _check_point(maze, start_point, "start_point")
    end = _check_point(maze, end_point, "end_point")
    return start, end


def open_neighbors(maze, point):
    """Yield passable 4-connected neighbours of a point as (row, col) tuples."""
    row, col = point
    rows, cols = maze.shape
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and int(maze[n_row, n_col]) == PATH_VALUE:
            yield (n_row, n_col)


def reconstruct_path(parents, end):
    """Build the path as a list of [row, col] from end back to start using parent links."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents[node]
    return path


def make_result(found, path, explored, elapsed, visited_order):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "visited_order": visited_order,
    }


def bfs_distances(maze, start):
    """Return a dict mapping every reachable open cell to its BFS distance from start."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbor in open_neighbors(maze, current):
            if neighbor not in dist:
                dist[neighbor] = dist[current] + 1
                queue.append(neighbor)
    return dist


def farthest_point(maze, start):
    """Return the open cell farthest (in steps) from start."""
    best, best_dist = start, -1
    for point, dist in bfs_distances(maze, start).items():
        if dist > best_dist:
            best, best_dist = point, dist
    return best


def count_open_components(maze):
    """Count connected components formed by passable cells."""
    seen = set()
    count = 0
    for row, col in np.argwhere(maze == PATH_VALUE):
        point = (int(row), int(col))
        if point in seen:
            continue
        count += 1
        seen.add(point)
        stack = [point]
        while stack:
            current = stack.pop()
            for neighbor in open_neighbors(maze, current):
                if neighbor not in seen:
                    seen.add(neighbor)
                    stack.append(neighbor)
    return count


def build_cell_grid(height, width, offset):
    """Return the row and column indices of logical cells for a maze of the given shape."""
    rows = list(range(offset, height, 2))
    cols = list(range(offset, width, 2))
    return rows, cols


def snap_to_cell(point, height, width, rows, cols):
    """Map a start coordinate onto the nearest logical cell index (i, j)."""
    row, col = coerce_point(point, "start_point")
    if not (0 <= row < height and 0 <= col < width):
        raise ValueError(f"start_point {[row, col]} is out of bounds for maze of shape {height}x{width}")
    if not rows or not cols:
        raise ValueError(f"maze size {height}x{width} is too small to contain any cells")
    i = min(max((row - rows[0]) // 2, 0), len(rows) - 1)
    j = min(max((col - cols[0]) // 2, 0), len(cols) - 1)
    return i, j
