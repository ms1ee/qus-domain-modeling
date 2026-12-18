"""Shared helpers for maze generators and pathfinding solvers."""

from collections import deque

import numpy as np

from config import ALGORITHM_ALIASES, PATH, WALL

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def is_integer(value):
    """Return True for Python or NumPy integers, excluding booleans."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def normalize_algorithm(algorithm, allowed):
    """Lower-case and alias-resolve an algorithm name, checking it is allowed."""
    if not isinstance(algorithm, str):
        raise TypeError(
            f"algorithm must be a string, got {type(algorithm).__name__}."
        )
    key = algorithm.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    if key not in allowed:
        raise ValueError(
            f"Unsupported algorithm {algorithm!r}; expected one of {list(allowed)}."
        )
    return key


def parse_coordinate(point, name="point"):
    """Convert a [row, column] list/tuple/array into an (int, int) tuple."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)):
        raise TypeError(
            f"{name} must be a list or tuple [row, column], got {type(point).__name__}."
        )
    if len(point) != 2:
        raise ValueError(
            f"{name} must contain exactly two values [row, column], got {len(point)}."
        )
    row, col = point
    if not is_integer(row) or not is_integer(col):
        raise TypeError(f"{name} coordinates must be integers, got {list(point)!r}.")
    return (int(row), int(col))


def to_coordinate_list(nodes):
    """Convert a sequence of (row, col) tuples into a list of [row, col] lists."""
    return [[int(r), int(c)] for r, c in nodes]


def check_point_in_maze(maze, point, name):
    """Raise ValueError if the point is out of bounds or on a wall."""
    rows, cols = maze.shape
    row, col = point
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape ({rows}, {cols})."
        )
    if int(maze[row, col]) != PATH:
        raise ValueError(f"{name} {[row, col]} is a wall cell (value 1).")


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search; return parsed (start, end) tuples."""
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}."
        )
    if maze_matrix.ndim != 2 or maze_matrix.size == 0:
        raise ValueError("maze_matrix must be a non-empty 2-dimensional array.")
    start = parse_coordinate(start_point, "start_point")
    end = parse_coordinate(end_point, "end_point")
    check_point_in_maze(maze_matrix, start, "start_point")
    check_point_in_maze(maze_matrix, end, "end_point")
    return start, end


def open_neighbors(grid, node):
    """Return the open (PATH) orthogonal neighbours of node in a list-of-lists grid."""
    rows = len(grid)
    cols = len(grid[0])
    row, col = node
    result = []
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row][n_col] == PATH:
            result.append((n_row, n_col))
    return result


def bfs_distances(grid, start):
    """Return a dict mapping every node reachable from start to its step distance."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in open_neighbors(grid, node):
            if neighbor not in dist:
                dist[neighbor] = dist[node] + 1
                queue.append(neighbor)
    return dist


def is_open_region_connected(maze):
    """Return True if all open (0) cells form a single connected region."""
    grid = np.asarray(maze).tolist()
    open_cells = [
        (r, c)
        for r, row in enumerate(grid)
        for c, value in enumerate(row)
        if value == PATH
    ]
    if not open_cells:
        return False
    reached = bfs_distances(grid, open_cells[0])
    return len(reached) == len(open_cells)


def reconstruct_path(parents, end):
    """Rebuild the start->end node sequence from a parent dictionary."""
    nodes = []
    node = end
    while node is not None:
        nodes.append(node)
        node = parents[node]
    nodes.reverse()
    return nodes


def build_result(found, nodes, explored, elapsed):
    """Assemble the standard search result dictionary used by all solvers."""
    path = to_coordinate_list(nodes) if found else []
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "search_time": float(elapsed),
        "path_length": len(path),
    }


def cell_grid_shape(rows, cols):
    """Return the number of cells per axis; cells sit at even matrix indices."""
    return ((rows + 1) // 2, (cols + 1) // 2)
