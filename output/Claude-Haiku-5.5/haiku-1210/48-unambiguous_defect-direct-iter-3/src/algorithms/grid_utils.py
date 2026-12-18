"""Shared helpers for coordinates, maze matrices, search and cell-grid generation.

Conventions used across the project:
    * maze matrices are 2-D numpy arrays where 0 is a passage and 1 is a wall;
    * every coordinate is a [row, column] pair of Python ints;
    * generated mazes place cells on odd indices (1, 3, 5, ...) and carve
      passages through the wall positions between neighbouring cells.
"""

from collections import deque

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1
MIN_MAZE_SIZE = 3
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))
CELL_DIRECTIONS = NEIGHBOR_OFFSETS


# ---------------------------------------------------------------------------
# Coordinate helpers
# ---------------------------------------------------------------------------

def to_coordinate(point, name="point"):
    """Convert a [row, col] point into a tuple of Python ints.

    Raises:
        TypeError: if the point is None, not a sequence, or has non-integer values.
        ValueError: if the point does not contain exactly two values.
    """
    if point is None:
        raise TypeError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        if point.ndim != 1:
            raise ValueError(f"{name} must be one-dimensional, got {point.ndim} dimensions")
        values = point.tolist()
    elif isinstance(point, (list, tuple)):
        values = list(point)
    else:
        raise TypeError(f"{name} must be a list, tuple or numpy.ndarray, got {type(point).__name__}")
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, col], got {len(values)}")
    coords = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} values must be integers, got {value!r}")
        coords.append(int(value))
    return coords[0], coords[1]


def check_in_bounds(point, shape, name="point"):
    """Raise ValueError if point (row, col) lies outside a matrix of given shape."""
    row, col = point
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {shape[0]}x{shape[1]}"
        )


def iter_neighbors(shape, node):
    """Yield the in-bounds 4-neighbours of node."""
    row, col = node
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < shape[0] and 0 <= n_col < shape[1]:
            yield (n_row, n_col)


# ---------------------------------------------------------------------------
# Maze matrix helpers
# ---------------------------------------------------------------------------

def validate_maze_matrix(maze_matrix):
    """Return maze_matrix as a 2-D numeric numpy array.

    Raises:
        TypeError: for None, non-numeric or object data.
        ValueError: for empty or non-2-D data.
    """
    if maze_matrix is None:
        raise TypeError("maze_matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # pragma: no cover - defensive
        raise TypeError(f"maze_matrix cannot be converted to an array: {exc}")
    if arr.dtype == object:
        raise TypeError("maze_matrix contains non-numeric or ragged values")
    if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
        raise TypeError(f"maze_matrix must be numeric, got dtype {arr.dtype}")
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimensions")
    return arr


def ensure_binary(grid):
    """Raise ValueError unless every value of grid is 0 (path) or 1 (wall)."""
    invalid = [value for value in np.unique(grid).tolist() if value not in (0, 1)]
    if invalid:
        raise ValueError(
            f"maze_matrix may only contain 0 (path) and 1 (wall); found invalid values {invalid}"
        )


def validate_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for pathfinding.

    Returns:
        (grid, start, end) where start and end are (row, col) tuples.

    Raises:
        TypeError / ValueError with a descriptive message on invalid input.
    """
    grid = validate_maze_matrix(maze_matrix)
    start = to_coordinate(start_point, "start_point")
    end = to_coordinate(end_point, "end_point")
    check_in_bounds(start, grid.shape, "start_point")
    check_in_bounds(end, grid.shape, "end_point")
    if grid[start] != PATH_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall")
    if grid[end] != PATH_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall")
    return grid, start, end


def reconstruct_path(parent, start, end):
    """Rebuild a list of [row, col] coordinates from a parent mapping."""
    path = [end]
    node = end
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return [[row, col] for row, col in path]


def build_search_result(algorithm, found, path, explored, elapsed):
    """Create the standard result dictionary returned by every solver."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": None,
    }


def is_valid_path(grid, path, start, end):
    """Check that path is a connected walk of passage cells from start to end."""
    if not path:
        return False
    if list(path[0]) != list(start) or list(path[-1]) != list(end):
        return False
    for row, col in path:
        if not (0 <= row < grid.shape[0] and 0 <= col < grid.shape[1]):
            return False
        if grid[row, col] != PATH_VALUE:
            return False
    for first, second in zip(path, path[1:]):
        if abs(first[0] - second[0]) + abs(first[1] - second[1]) != 1:
            return False
    return True


def count_open_components(grid):
    """Count the number of connected regions of passage cells."""
    open_mask = np.asarray(grid) == PATH_VALUE
    visited = np.zeros(open_mask.shape, dtype=bool)
    components = 0
    for row, col in zip(*np.nonzero(open_mask)):
        row, col = int(row), int(col)
        if visited[row, col]:
            continue
        components += 1
        visited[row, col] = True
        queue = deque([(row, col)])
        while queue:
            node = queue.popleft()
            for neighbor in iter_neighbors(open_mask.shape, node):
                if open_mask[neighbor] and not visited[neighbor]:
                    visited[neighbor] = True
                    queue.append(neighbor)
    return components


# ---------------------------------------------------------------------------
# Cell-grid helpers for generators
# ---------------------------------------------------------------------------

def normalize_size(size):
    """Return (rows, cols) for an int or a (rows, cols) pair.

    Raises:
        TypeError: for unsupported types.
        ValueError: for non-positive or too-small sizes.
    """
    if isinstance(size, bool):
        raise TypeError("size must be an int or a (rows, cols) pair, not bool")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        values = list(size)
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise TypeError(f"size values must be integers, got {value!r}")
        rows, cols = int(values[0]), int(values[1])
    else:
        raise TypeError("size must be an int or a (rows, cols) pair")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_SIZE}x{MIN_MAZE_SIZE}, got {rows}x{cols}"
        )
    return rows, cols


def cell_dimensions(rows, cols):
    """Return the number of logical cells (cell_rows, cell_cols) for a matrix size."""
    return (rows - 1) // 2, (cols - 1) // 2


def cell_to_matrix(cell_row, cell_col):
    """Map a logical cell index to its matrix position."""
    return 2 * cell_row + 1, 2 * cell_col + 1


def snap_start_point(start_point, rows, cols):
    """Map a requested start coordinate to the nearest logical cell.

    Returns:
        (cell_row, cell_col) tuple.
    """
    point = to_coordinate(start_point, "start_point")
    check_in_bounds(point, (rows, cols), "start_point")
    cell_rows, cell_cols = cell_dimensions(rows, cols)
    return min(point[0] // 2, cell_rows - 1), min(point[1] // 2, cell_cols - 1)


def cell_end_point(cell_rows, cell_cols):
    """Return the [row, col] matrix position of the bottom-right cell."""
    row, col = cell_to_matrix(cell_rows - 1, cell_cols - 1)
    return [row, col]
