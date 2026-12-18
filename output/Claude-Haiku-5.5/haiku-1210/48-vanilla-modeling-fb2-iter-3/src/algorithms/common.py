"""Shared helpers for maze generation and search algorithms.

Coordinate convention: every coordinate is a [row, column] pair.
Maze matrices are 2-D numpy arrays where 0 marks a path and 1 marks a wall.
"""

import time  # noqa: F401  (kept for consumers that time searches with this module)
from collections import deque
from dataclasses import dataclass

import numpy as np

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Outcome of a single pathfinding run."""

    path: list
    nodes_explored: int
    search_time: float
    path_length: int
    found: bool = True
    message: str = ""

    def to_dict(self):
        """Convert the result to a plain dictionary."""
        return {
            "found_solution": bool(self.found),
            "path": self.path,
            "explored_nodes_count": int(self.nodes_explored),
            "path_length": int(self.path_length),
            "search_time": float(self.search_time),
            "message": self.message,
        }


def normalize_maze_size(size):
    """Validate a maze size and return the odd matrix side length.

    Even sizes are increased by one so that cells sit on even indices and
    walls/passages fill the odd indices.
    """
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise ValueError(f"size must be an integer, got {type(size).__name__}")
    size = int(size)
    if size <= 0:
        raise ValueError(f"size must be positive, got {size}")
    if size < 3:
        raise ValueError(f"size must be at least 3, got {size}")
    if size % 2 == 0:
        size += 1
    return size


def parse_coordinate(point, shape, name="point"):
    """Parse a [row, column] coordinate and check it lies inside the shape."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a [row, column] pair")
    try:
        values = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, column] pair") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(values)}")
    coords = []
    for value in values:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze shape {tuple(shape)}"
        )
    return (row, col)


def resolve_generation_start(start_point, size):
    """Map a requested start point onto the nearest cell for generation.

    Cells live on even coordinates, so an odd coordinate is snapped down to
    the cell that contains it.
    """
    if start_point is None:
        return (0, 0)
    row, col = parse_coordinate(start_point, (size, size), "start_point")
    return (row - row % 2, col - col % 2)


def validate_maze_matrix(maze_matrix):
    """Validate a maze matrix and return a uint8 copy.

    Raises ValueError with a descriptive message on any invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # pragma: no cover - defensive
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if not (np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.floating)):
        raise ValueError(f"maze matrix must be numeric, got dtype {arr.dtype}")
    invalid = np.setdiff1d(np.unique(arr), [0, 1])
    if invalid.size:
        raise ValueError(f"maze matrix contains values other than 0 and 1: {invalid.tolist()}")
    return arr.astype(np.uint8)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs.

    Returns (grid, start, end, blocked_message). blocked_message is None when
    both endpoints are open paths.
    """
    grid = validate_maze_matrix(maze_matrix)
    start = parse_coordinate(start_point, grid.shape, "start_point")
    end = parse_coordinate(end_point, grid.shape, "end_point")
    blocked = None
    if grid[start[0], start[1]] != 0:
        blocked = f"start point {list(start)} is a wall"
    elif grid[end[0], end[1]] != 0:
        blocked = f"end point {list(end)} is a wall"
    return grid, start, end, blocked


def open_neighbors(grid, row, col):
    """Return open (0-valued) orthogonal neighbours of a cell as tuples."""
    rows, cols = grid.shape
    result = []
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row, n_col] == 0:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent, end):
    """Rebuild a [row, col] path from a parent map ending at `end`."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    return path


def reachable_cells(grid, start):
    """Return the set of open cells reachable from start (4-connectivity)."""
    seen = {start}
    queue = deque([start])
    while queue:
        row, col = queue.popleft()
        for neighbor in open_neighbors(grid, row, col):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return seen


def open_cells_connected(grid):
    """True when all open cells form a single connected region."""
    open_points = np.argwhere(grid == 0)
    if open_points.size == 0:
        return False
    first = (int(open_points[0][0]), int(open_points[0][1]))
    return len(reachable_cells(grid, first)) == len(open_points)
