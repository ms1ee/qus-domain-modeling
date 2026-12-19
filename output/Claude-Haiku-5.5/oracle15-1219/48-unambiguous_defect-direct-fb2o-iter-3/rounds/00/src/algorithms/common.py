"""Shared helpers for maze generation and solving algorithms."""

import numbers

import numpy as np

from config import DIRECTIONS, MAX_MAZE_SIZE, PATH, WALL


def _is_int(value):
    return isinstance(value, numbers.Integral) and not isinstance(value, bool)


def normalize_size(size):
    """Return (rows, cols) cell counts from an int or a (rows, cols) pair."""
    if _is_int(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple)) and len(size) == 2 and all(_is_int(x) for x in size):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair of integers")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got {size}")
    if rows > MAX_MAZE_SIZE or cols > MAX_MAZE_SIZE:
        raise ValueError(f"maze size must not exceed {MAX_MAZE_SIZE} cells per side, got {size}")
    return rows, cols


def normalize_point(point, rows, cols, name="start_point"):
    """Validate a cell coordinate [row, col] against a rows x cols cell grid."""
    if isinstance(point, np.ndarray):
        seq = point.tolist()
    elif isinstance(point, (list, tuple)):
        seq = list(point)
    else:
        raise TypeError(f"{name} must be a [row, column] list, tuple or ndarray")
    if len(seq) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, column]")
    if not all(_is_int(x) for x in seq):
        raise TypeError(f"{name} coordinates must be integers, got {seq}")
    row, col = int(seq[0]), int(seq[1])
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(f"{name} {[row, col]} is out of bounds for a {rows}x{cols} cell grid")
    return row, col


def new_maze_matrix(rows, cols):
    """Create a fully walled matrix of shape (2*rows+1, 2*cols+1), dtype uint8."""
    return np.full((2 * rows + 1, 2 * cols + 1), WALL, dtype=np.uint8)


def cell_to_matrix(cell):
    """Convert a cell index [r, c] to its matrix coordinate [2r+1, 2c+1]."""
    row, col = cell
    return (2 * row + 1, 2 * col + 1)


def as_point(point):
    """Convert a [row, col] sequence or ndarray to a tuple of Python ints."""
    return (int(point[0]), int(point[1]))


def open_neighbors(maze, row, col):
    """Yield in-bounds open (path) neighbours of matrix cell (row, col)."""
    height, width = maze.shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and maze[n_row, n_col] == PATH:
            yield (n_row, n_col)


def reconstruct_path(parent, start, end):
    """Rebuild the start->end node list from a parent map."""
    path = [end]
    node = end
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return path


def build_result(path, explored, elapsed):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(path),
        "path": [[int(r), int(c)] for r, c in path],
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }
