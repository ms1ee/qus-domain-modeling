"""Shared helpers for maze generation and solving."""

from collections import deque

import numpy as np

from config import DIRECTIONS, PATH


def is_integer(value):
    """Return True for Python or numpy integers, excluding booleans."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def normalize_size(size):
    """Convert an int or (rows, cols) pair into a validated (rows, cols) tuple."""
    if is_integer(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple)) and len(size) == 2 and all(is_integer(v) for v in size):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair of integers")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got {size}")
    return rows, cols


def normalize_point(point, rows, cols, name="point"):
    """Validate a [row, column] point against maze bounds and return it as a list."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2 or not all(is_integer(v) for v in point):
        raise TypeError(f"{name} must be a [row, column] pair of integers")
    row, col = int(point[0]), int(point[1])
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape ({rows}, {cols})"
        )
    return [row, col]


def lattice_end(start, rows, cols):
    """Return the bottom-right lattice cell that shares parity with the start cell."""
    sr, sc = start
    end_row = sr + 2 * ((rows - 1 - sr) // 2)
    end_col = sc + 2 * ((cols - 1 - sc) // 2)
    return [end_row, end_col]


def in_bounds(row, col, rows, cols):
    """Return True if (row, col) lies inside a rows x cols grid."""
    return 0 <= row < rows and 0 <= col < cols


def check_maze_matrix(maze_matrix):
    """Validate a maze matrix and return it as a numpy array.

    Raises TypeError or ValueError with a descriptive message when invalid.
    """
    if isinstance(maze_matrix, np.ndarray):
        maze = maze_matrix
    elif isinstance(maze_matrix, (list, tuple)):
        try:
            maze = np.array(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"maze matrix could not be converted to an array: {exc}") from exc
    else:
        raise TypeError("maze_matrix must be a numpy.ndarray or a nested list")
    if maze.size == 0:
        raise ValueError("maze matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got shape {maze.shape}")
    if maze.dtype.kind not in "iu":
        raise TypeError(f"maze matrix must have an integer data type, got {maze.dtype}")
    if not np.isin(maze, (0, 1)).all():
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall) values")
    return maze


def to_grid(maze):
    """Convert a maze array to a list of lists of Python ints for fast traversal."""
    return maze.tolist()


def passable_neighbors(grid, node):
    """Return the orthogonal neighbours of node that are path cells."""
    rows = len(grid)
    cols = len(grid[0])
    row, col = node
    result = []
    for dr, dc in DIRECTIONS:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] == PATH:
            result.append((nr, nc))
    return result


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (maze_array, start_tuple, end_tuple)."""
    maze = check_maze_matrix(maze_matrix)
    rows, cols = maze.shape
    start = normalize_point(start_point, rows, cols, "start_point")
    end = normalize_point(end_point, rows, cols, "end_point")
    if maze[start[0], start[1]] != PATH:
        raise ValueError(f"start_point {start} lies on a wall")
    if maze[end[0], end[1]] != PATH:
        raise ValueError(f"end_point {end} lies on a wall")
    return maze, (start[0], start[1]), (end[0], end[1])


def reconstruct_path(parent, end):
    """Build a path list [row, col] ordered from end back to start using parent links."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parent[node]
    return path


def make_result(found, path, explored, elapsed, visit_order):
    """Assemble the standard result dictionary returned by every solver."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "visit_order": visit_order,
    }


def reachable_set(grid, start):
    """Return the set of path cells reachable from start (inclusive)."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in passable_neighbors(grid, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def count_path_components(maze):
    """Count connected components formed by path cells in a maze array."""
    grid = to_grid(maze)
    seen = set()
    components = 0
    for r, row in enumerate(grid):
        for c, value in enumerate(row):
            if value == PATH and (r, c) not in seen:
                components += 1
                seen |= reachable_set(grid, (r, c))
    return components
