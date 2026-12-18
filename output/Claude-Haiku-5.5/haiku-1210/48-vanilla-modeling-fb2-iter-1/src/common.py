"""Shared helper functions used across the maze project."""

from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def validate_size(size):
    """Return size as a positive int, raising TypeError or ValueError otherwise."""
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise TypeError(f"size must be an integer, got {type(size).__name__}")
    size = int(size)
    if size < 1:
        raise ValueError(f"size must be a positive integer, got {size}")
    return size


def normalize_point(point, name="point"):
    """Convert a [row, column] sequence to a list of two python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {type(value).__name__}")
        values.append(int(value))
    return values


def snap_to_cell(point, size, name="start_point"):
    """Snap a point onto the even-even cell lattice of a maze of the given size."""
    row, col = normalize_point(point, name)
    if not (0 <= row < size and 0 <= col < size):
        raise ValueError(f"{name} {[row, col]} is out of bounds for maze size {size}")
    return [row - row % 2, col - col % 2]


def is_numeric_dtype(dtype):
    """Return True when dtype is a numeric or boolean numpy dtype."""
    return np.issubdtype(dtype, np.number) or np.issubdtype(dtype, np.bool_)


def validate_maze_array(maze, name="maze_matrix"):
    """Raise TypeError or ValueError if maze is not a usable 0/1 2-D numeric array."""
    if not isinstance(maze, np.ndarray):
        raise TypeError(f"{name} must be a numpy.ndarray, got {type(maze).__name__}")
    if maze.size == 0:
        raise ValueError(f"{name} is empty")
    if maze.ndim != 2:
        raise ValueError(f"{name} must be 2-dimensional, got shape {maze.shape}")
    if not is_numeric_dtype(maze.dtype):
        raise TypeError(f"{name} must contain numeric values, got dtype {maze.dtype}")
    if not np.isin(maze, [0, 1]).all():
        raise ValueError(f"{name} may only contain 0 (path) and 1 (wall)")
    return maze


def check_open_point(maze, point, name="point"):
    """Raise ValueError if point is outside the maze or lies on a wall."""
    row, col = point
    rows, cols = maze.shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(f"{name} {[row, col]} is out of bounds for maze shape {maze.shape}")
    if maze[row, col] != 0:
        raise ValueError(f"{name} {[row, col]} is a wall, not a path cell")


def open_neighbors(maze, row, col):
    """Return the 4-neighbours of (row, col) that are open paths (value 0)."""
    rows, cols = maze.shape
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == 0:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent, start, end):
    """Rebuild a [row, col] path from start to end using a parent map."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        if node == start:
            break
        node = parent.get(node)
    path.reverse()
    return path


def make_result(algorithm, found, path, explored, elapsed):
    """Build the standard search result dictionary."""
    return {
        "algorithm": algorithm,
        "success": True,
        "error": None,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def reachable_cells(maze, start):
    """Return the set of open cells reachable from start (flood fill)."""
    start = (int(start[0]), int(start[1]))
    if maze[start] != 0:
        return set()
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node[0], node[1]):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def count_open_components(maze):
    """Count the number of separate open regions in the maze."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for row, col in np.argwhere(maze == 0):
        row, col = int(row), int(col)
        if seen[row, col]:
            continue
        count += 1
        for node in reachable_cells(maze, (row, col)):
            seen[node] = True
    return count
