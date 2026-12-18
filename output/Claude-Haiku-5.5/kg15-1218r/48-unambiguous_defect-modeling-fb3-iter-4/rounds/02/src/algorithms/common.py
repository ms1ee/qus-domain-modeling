"""Shared constants, helpers and result structures for maze algorithms."""

from dataclasses import dataclass, field

import numpy as np

WALL = 1
OPEN = 0
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class PathResult:
    """Result of a pathfinding run."""

    path: list = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False

    def to_dict(self):
        """Return the result as a plain dictionary."""
        return {
            "found_solution": bool(self.found),
            "path": [[int(p[0]), int(p[1])] for p in self.path],
            "explored_nodes_count": int(self.nodes_explored),
            "path_length": int(self.path_length),
            "search_time": float(self.search_time),
        }


def parse_point(point, name="point"):
    """Convert a [row, column] point into a tuple of Python integers.

    Raises TypeError or ValueError with a descriptive message on bad input.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)):
        raise TypeError(
            f"{name} must be a list or tuple of two integers, "
            f"got {type(point).__name__}"
        )
    if len(point) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, col]")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers")
        values.append(int(value))
    return (values[0], values[1])


def neighbors_of(maze, node):
    """Return the open 4-connected neighbours of node inside the maze."""
    rows, cols = maze.shape
    row, col = node
    result = []
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == OPEN:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent, start, end):
    """Rebuild a list of [row, col] coordinates from a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    if not path or path[0] != [int(start[0]), int(start[1])]:
        raise RuntimeError("internal error: reconstructed path does not start at start point")
    return path


def normalize_size(size):
    """Normalize a maze size to odd (rows, cols) dimensions.

    size may be an int (square maze) or a (rows, cols) pair. Even dimensions
    are reduced by one so that the maze has wall borders and cell grid.
    """
    if isinstance(size, (list, tuple)) and len(size) == 2:
        rows_raw, cols_raw = size
    elif isinstance(size, (int, np.integer)) and not isinstance(size, bool):
        rows_raw = cols_raw = size
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair of integers")
    for value in (rows_raw, cols_raw):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError("size must be an integer or a (rows, cols) pair of integers")
    rows, cols = int(rows_raw), int(cols_raw)
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
    if rows < 3 or cols < 3:
        raise ValueError(f"maze size must be at least 3 in each dimension, got ({rows}, {cols})")
    if rows % 2 == 0:
        rows -= 1
    if cols % 2 == 0:
        cols -= 1
    return rows, cols


def prepare_start(rows, cols, start_point):
    """Map a start point onto the cell grid of a maze.

    Returns ((cell_row, cell_col), [matrix_row, matrix_col]) where the matrix
    coordinate is the open cell that the start point belongs to.
    Raises ValueError when the start point is out of bounds.
    """
    if start_point is None:
        start_point = [0, 0]
    row, col = parse_point(start_point, "start_point")
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"start_point {[row, col]} is out of bounds for maze of shape ({rows}, {cols})"
        )
    cell_rows = (rows - 1) // 2
    cell_cols = (cols - 1) // 2
    cell_r = min(row // 2, cell_rows - 1)
    cell_c = min(col // 2, cell_cols - 1)
    return (cell_r, cell_c), [2 * cell_r + 1, 2 * cell_c + 1]
