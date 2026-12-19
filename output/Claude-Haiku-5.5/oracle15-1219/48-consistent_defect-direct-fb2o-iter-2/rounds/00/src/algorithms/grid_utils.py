"""Shared grid helpers used by generators, solvers, the validator and utilities.

Coordinates are always (row, column) tuples internally and [row, column]
lists in public results.
"""

from collections import deque

import numpy as np

from config import DIRECTIONS, MAX_MAZE_CELLS, PATH, WALL


def normalize_algorithm_name(name, supported):
    """Normalise an algorithm name (e.g. 'A*', 'a_star') and check it is supported."""
    if not isinstance(name, str):
        raise TypeError("algorithm name must be a string")
    key = (
        name.strip()
        .lower()
        .replace("*", "star")
        .replace("_", "")
        .replace("-", "")
        .replace(" ", "")
    )
    if key not in supported:
        raise ValueError(
            f"unsupported algorithm '{name}'; expected one of: {', '.join(supported)}"
        )
    return key


def validate_maze_array(maze_matrix):
    """Ensure the input is a non-empty 2D integer/bool array containing only 0 and 1.

    Returns the same array on success; raises TypeError or ValueError otherwise.
    """
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
        )
    dtype = maze_matrix.dtype
    if not (np.issubdtype(dtype, np.integer) or np.issubdtype(dtype, np.bool_)):
        raise TypeError(
            f"maze_matrix must have an integer or boolean dtype, got {dtype}"
        )
    invalid = ~((maze_matrix == 0) | (maze_matrix == 1))
    if np.any(invalid):
        raise ValueError(
            f"maze_matrix contains {int(np.sum(invalid))} value(s) other than 0 and 1"
        )
    return maze_matrix


def parse_point(point, shape, name="point"):
    """Convert a [row, col] coordinate into a validated (row, col) tuple of ints."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a coordinate pair [row, col]")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers")
        values.append(int(value))
    row, col = values
    if shape is not None and not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze shape {tuple(shape)}"
        )
    return (row, col)


def parse_size(size):
    """Parse a maze size given as an int or a (rows, cols) pair."""
    if isinstance(size, bool):
        raise TypeError("size must be an int or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        values = []
        for value in size:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise TypeError("size dimensions must be integers")
            values.append(int(value))
        rows, cols = values
    else:
        raise TypeError("size must be an int or a (rows, cols) pair")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    if rows * cols > MAX_MAZE_CELLS:
        raise ValueError(
            f"maze size {rows}x{cols} exceeds the limit of {MAX_MAZE_CELLS} elements"
        )
    return rows, cols


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search; return (maze, start, end)."""
    maze = validate_maze_array(maze_matrix)
    start = parse_point(start_point, maze.shape, "start_point")
    end = parse_point(end_point, maze.shape, "end_point")
    if maze[start] != PATH:
        raise ValueError(f"start point {list(start)} is a wall")
    if maze[end] != PATH:
        raise ValueError(f"end point {list(end)} is a wall")
    return maze, start, end


def passable_neighbors(maze, node):
    """Return open 4-neighbours of node in DIRECTIONS order."""
    row, col = node
    rows, cols = maze.shape
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent, end):
    """Rebuild a start-to-end node list from a parent map (start maps to None)."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def to_coords(nodes):
    """Convert (row, col) tuples into [row, col] lists of Python ints."""
    return [[int(row), int(col)] for row, col in nodes]


def build_search_result(found, nodes, visited_order, elapsed, max_frontier):
    """Assemble the common solver result dictionary."""
    path = to_coords(nodes) if found else []
    return {
        "found_solution": bool(found),
        "path": path,
        "visited_order": to_coords(visited_order),
        "explored_nodes_count": len(visited_order),
        "path_length": len(path),
        "search_time": float(elapsed),
        "max_frontier_size": int(max_frontier),
        "error": None,
    }


def farthest_cell(maze, start):
    """Return (cell, distance) of the open cell farthest (in steps) from start."""
    dist = {start: 0}
    queue = deque([start])
    far = start
    while queue:
        node = queue.popleft()
        if dist[node] > dist[far]:
            far = node
        for neighbour in passable_neighbors(maze, node):
            if neighbour not in dist:
                dist[neighbour] = dist[node] + 1
                queue.append(neighbour)
    return far, dist[far]


def count_components(maze):
    """Count connected components of open cells (4-connectivity)."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    components = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == PATH and not seen[row, col]:
                components += 1
                seen[row, col] = True
                queue = deque([(row, col)])
                while queue:
                    node = queue.popleft()
                    for neighbour in passable_neighbors(maze, node):
                        if not seen[neighbour]:
                            seen[neighbour] = True
                            queue.append(neighbour)
    return components


def cell_grid_shape(rows, cols):
    """Number of logical maze cells along each axis for a matrix of size rows x cols."""
    return (rows + 1) // 2, (cols + 1) // 2


def cell_to_matrix(cell):
    """Matrix coordinate of a logical cell."""
    return 2 * cell[0], 2 * cell[1]


def cell_start_for_point(point, cell_shape):
    """Map a matrix coordinate to the logical cell that contains it."""
    n_rows, n_cols = cell_shape
    return min(point[0] // 2, n_rows - 1), min(point[1] // 2, n_cols - 1)


def carve_between(matrix, cell_a, cell_b):
    """Open two adjacent logical cells and the passage between them."""
    row_a, col_a = cell_to_matrix(cell_a)
    row_b, col_b = cell_to_matrix(cell_b)
    matrix[row_a, col_a] = PATH
    matrix[row_b, col_b] = PATH
    matrix[(row_a + row_b) // 2, (col_a + col_b) // 2] = PATH


def connect_point(matrix, point, target):
    """Open an L-shaped corridor from point to target (both matrix coordinates)."""
    row, col = point
    t_row, t_col = target
    matrix[row, col] = PATH
    step = 1 if t_row > row else -1
    while row != t_row:
        row += step
        matrix[row, col] = PATH
    step = 1 if t_col > col else -1
    while col != t_col:
        col += step
        matrix[row, col] = PATH
