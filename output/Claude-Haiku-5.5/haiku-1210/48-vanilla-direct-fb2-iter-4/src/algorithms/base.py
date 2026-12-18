"""Shared helpers for maze generation, solving, validation and analysis.

Coordinates everywhere use the [row, column] convention.
Maze matrices use 0 for passable cells (paths) and 1 for walls.
"""

from collections import deque

import numpy as np

from config import DIRECTIONS, MIN_MAZE_DIMENSION


# ---------------------------------------------------------------------------
# Coordinate helpers
# ---------------------------------------------------------------------------

def normalize_point(point, name="point"):
    """Convert a coordinate into a plain ``[row, column]`` list of ints.

    Raises:
        ValueError: if the point is None, not a pair, or has non-integer entries.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return coords


def is_in_bounds(shape, row, col):
    """Return True when (row, col) lies inside a matrix of the given shape."""
    return 0 <= row < shape[0] and 0 <= col < shape[1]


def open_neighbors(open_mask, row, col):
    """Return the 4-connected open (passable) neighbours of a cell as tuples."""
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row = row + d_row
        n_col = col + d_col
        if is_in_bounds(open_mask.shape, n_row, n_col) and open_mask[n_row, n_col]:
            result.append((n_row, n_col))
    return result


def manhattan_distance(a, b):
    """Manhattan distance between two (row, col) coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


# ---------------------------------------------------------------------------
# Search input / result helpers
# ---------------------------------------------------------------------------

def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return ``(maze, start, end)``.

    Raises:
        ValueError: with a descriptive message for any invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    try:
        maze = np.asarray(maze_matrix)
    except Exception as exc:  # pragma: no cover - defensive
        raise ValueError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if maze.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got shape {maze.shape}")
    if maze.dtype.kind not in "biuf":
        raise ValueError(f"maze_matrix must contain numeric values, got dtype {maze.dtype}")

    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        if not is_in_bounds(maze.shape, point[0], point[1]):
            raise ValueError(
                f"{name} {point} is out of bounds for maze of shape {maze.shape}"
            )
        if maze[point[0], point[1]] != 0:
            raise ValueError(f"{name} {point} is a wall (value 1), not a path")
    return maze, start, end


def build_path(parent, end_node):
    """Reconstruct a path ``[[r, c], ...]`` from a parent map (start maps to None)."""
    path = []
    node = end_node
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    return path


def search_success(algorithm, path, explored, search_time):
    """Build the standard result dictionary for a successful search."""
    return {
        "algorithm": algorithm,
        "found_solution": True,
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
        "error": None,
    }


def search_failure(algorithm, error, explored=0, search_time=0.0):
    """Build the standard result dictionary for a failed search."""
    return {
        "algorithm": algorithm,
        "found_solution": False,
        "path": [],
        "explored_nodes_count": int(explored),
        "path_length": 0,
        "search_time": float(search_time),
        "error": error,
    }


# ---------------------------------------------------------------------------
# Maze structure helpers
# ---------------------------------------------------------------------------

def ensure_maze_array(maze_matrix):
    """Ensure the object is a valid 0/1 integer 2-D numpy array.

    Returns:
        The same array.

    Raises:
        ValueError: with a descriptive message otherwise.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if not isinstance(maze_matrix, np.ndarray):
        raise ValueError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}")
    if maze_matrix.dtype.kind not in "biu":
        raise ValueError(
            f"maze_matrix must hold integer values (uint8 expected), got dtype {maze_matrix.dtype}"
        )
    if not np.all(np.isin(maze_matrix, [0, 1])):
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall)")
    return maze_matrix


def bfs_distances(open_mask, start):
    """Breadth-first search over open cells.

    Returns:
        (distances, order): dict mapping (row, col) -> step distance from start,
        and the list of nodes in BFS visiting order.
    """
    start_t = (int(start[0]), int(start[1]))
    distances = {start_t: 0}
    order = [start_t]
    queue = deque([start_t])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(open_mask, node[0], node[1]):
            if neighbour not in distances:
                distances[neighbour] = distances[node] + 1
                order.append(neighbour)
                queue.append(neighbour)
    return distances, order


def count_open_components(open_mask):
    """Count the number of connected regions of open cells."""
    visited = np.zeros(open_mask.shape, dtype=bool)
    components = 0
    for row, col in zip(*np.nonzero(open_mask)):
        row = int(row)
        col = int(col)
        if visited[row, col]:
            continue
        components += 1
        _, order = bfs_distances(open_mask, (row, col))
        for node in order:
            visited[node[0], node[1]] = True
    return components


def find_farthest_cell(open_mask, start):
    """Return the open cell farthest (in steps) from start as [row, col]."""
    _, order = bfs_distances(open_mask, start)
    last = order[-1]
    return [int(last[0]), int(last[1])]


def normalize_size(size):
    """Normalise a maze size into odd ``(rows, cols)`` dimensions.

    An int or a (rows, cols) pair is accepted. Dimensions below
    MIN_MAZE_DIMENSION are raised to it, and even dimensions are increased
    by one so that the cell grid lies on even indices.

    Raises:
        ValueError: for non-positive or malformed sizes.
    """
    if isinstance(size, bool):
        raise ValueError("size must be a positive integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        dims = [int(size), int(size)]
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        dims = []
        for value in size:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise ValueError(f"maze dimensions must be integers, got {value!r}")
            dims.append(int(value))
    else:
        raise ValueError("size must be a positive integer or a (rows, cols) pair")

    normalized = []
    for dim in dims:
        if dim <= 0:
            raise ValueError(f"maze dimensions must be positive, got {dim}")
        dim = max(dim, MIN_MAZE_DIMENSION)
        if dim % 2 == 0:
            dim += 1
        normalized.append(dim)
    return normalized[0], normalized[1]


def normalize_generation_start(start_point, rows, cols):
    """Validate and snap a generation start point to the cell grid.

    Cells live on even indices, so an odd coordinate is rounded down to the
    nearest even index. The default start point is [0, 0].

    Raises:
        ValueError: if the point is malformed or out of bounds.
    """
    if start_point is None:
        start_point = [0, 0]
    point = normalize_point(start_point, "start_point")
    if not is_in_bounds((rows, cols), point[0], point[1]):
        raise ValueError(
            f"start_point {point} is out of bounds for maze of size {rows}x{cols}"
        )
    return [point[0] - point[0] % 2, point[1] - point[1] % 2]


def finalize_generated_maze(maze, start):
    """Compute the end point of a generated maze and build the result dict."""
    open_mask = maze == 0
    end = find_farthest_cell(open_mask, start)
    return {
        "maze_matrix": maze.astype(np.uint8),
        "start_point": [int(start[0]), int(start[1])],
        "end_point": end,
    }
