"""Shared helpers for maze representation, coordinates and graph search.

Coordinate convention: every coordinate is a [row, column] pair.
Maze convention: 0 is an open path, 1 is a wall.
"""

import numbers
from collections import deque

import numpy as np

from config import WALL, PATH, DIRECTIONS


def normalize_size(size):
    """Convert a size argument into a (rows, columns) tuple of positive ints."""
    if isinstance(size, (bool, np.bool_)):
        raise TypeError("maze size must be an integer or a (rows, columns) pair")
    if isinstance(size, numbers.Integral):
        values = [int(size), int(size)]
    elif (isinstance(size, (tuple, list, np.ndarray))
          and np.ndim(size) == 1 and len(size) == 2):
        values = []
        for item in size:
            if isinstance(item, (bool, np.bool_)) or not isinstance(item, numbers.Integral):
                raise TypeError("maze size entries must be integers")
            values.append(int(item))
    else:
        raise TypeError("maze size must be an integer or a (rows, columns) pair")
    rows, cols = values
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    return rows, cols


def normalize_point(point, shape, name="point"):
    """Validate a [row, column] coordinate against a maze shape.

    Returns:
        list [row, column] of Python ints.
    """
    if point is None or isinstance(point, (str, bytes, dict, set)):
        raise TypeError(f"{name} must be a [row, column] pair")
    try:
        arr = np.asarray(point)
    except Exception as exc:
        raise TypeError(f"{name} must be a [row, column] pair") from exc
    if arr.shape != (2,):
        raise ValueError(f"{name} must be a [row, column] pair, got shape {arr.shape}")
    if np.issubdtype(arr.dtype, np.floating) and np.all(np.mod(arr, 1) == 0):
        arr = arr.astype(np.int64)
    if not np.issubdtype(arr.dtype, np.integer):
        raise TypeError(f"{name} must contain integer coordinates, got dtype {arr.dtype}")
    row, col = int(arr[0]), int(arr[1])
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return [row, col]


def coerce_maze(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array of 0/1 values.

    Raises:
        TypeError: for non-numeric content.
        ValueError: for None, empty, non-2D or out-of-range content.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:
        raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix must not be empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-D, got {arr.ndim}-D")
    if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
        raise TypeError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze matrix values must be 0 (path) or 1 (wall) only")
    return arr.astype(np.uint8)


def neighbors4(cell, shape):
    """Yield in-bounds orthogonal neighbours of a cell."""
    r, c = cell
    rows, cols = shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols:
            yield (nr, nc)


def open_neighbors(cell, grid, rows, cols):
    """Yield in-bounds neighbours that are open paths in a list-of-lists grid."""
    r, c = cell
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] == PATH:
            yield (nr, nc)


def count_components(maze):
    """Count connected regions formed by open (0) cells."""
    grid = (np.asarray(maze) == PATH).tolist()
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    seen = [[False] * cols for _ in range(rows)]
    components = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] and not seen[r][c]:
                components += 1
                seen[r][c] = True
                queue = deque([(r, c)])
                while queue:
                    cur = queue.popleft()
                    for nb in neighbors4(cur, (rows, cols)):
                        nr, nc = nb
                        if grid[nr][nc] and not seen[nr][nc]:
                            seen[nr][nc] = True
                            queue.append(nb)
    return components


def cell_grid_shape(rows, cols):
    """Shape of the logical cell grid used by the maze generators."""
    return (rows + 1) // 2, (cols + 1) // 2


def cell_to_pixel(cell):
    """Map a logical cell (i, j) to its matrix position [2i, 2j]."""
    return [2 * cell[0], 2 * cell[1]]


def resolve_start_cell(start_point, cell_shape):
    """Map a matrix start coordinate to the logical cell that contains it."""
    nr, nc = cell_shape
    return (min(start_point[0] // 2, nr - 1), min(start_point[1] // 2, nc - 1))


def carve_cell(maze, cell):
    """Open the matrix position of a logical cell."""
    maze[2 * cell[0], 2 * cell[1]] = PATH


def carve_passage(maze, a, b):
    """Open the wall between two adjacent logical cells and the cell b."""
    maze[a[0] + b[0], a[1] + b[1]] = PATH
    carve_cell(maze, b)


def validate_search_endpoints(maze, start_point, end_point):
    """Validate start and end coordinates for a search on an open maze.

    Returns:
        (start, end) as [row, column] lists.
    """
    start = normalize_point(start_point, maze.shape, "start_point")
    end = normalize_point(end_point, maze.shape, "end_point")
    if maze[start[0], start[1]] != PATH:
        raise ValueError(f"start_point {start} is a wall")
    if maze[end[0], end[1]] != PATH:
        raise ValueError(f"end_point {end} is a wall")
    return start, end


def reconstruct_path(parent, end_node):
    """Rebuild a [row, column] path list from a parent mapping."""
    path = []
    node = end_node
    while node is not None:
        path.append([node[0], node[1]])
        node = parent[node]
    path.reverse()
    return path


def make_search_result(found, path, explored, search_time):
    """Build the uniform result dictionary returned by every solver.

    path_length is the number of steps (edges) in the path.
    """
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path) - 1 if path else 0,
        "search_time": float(search_time),
    }
