"""Shared helpers for maze search algorithms."""

import numpy as np

from maze_validator import MazeValidator, normalize_point

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def failure_result(algorithm, message):
    """Build a search result describing invalid input or an error."""
    return {
        "algorithm": algorithm,
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "error": message,
    }


def build_result(algorithm, path, explored, elapsed):
    """Build a standard search result.

    ``path_length`` is the number of coordinates in the path (start and end
    included), so it is comparable across algorithms.
    """
    return {
        "algorithm": algorithm,
        "found_solution": len(path) > 0,
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": None,
    }


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs.

    Returns (maze, start, end, error). On success error is None and
    start/end are (row, col) tuples of Python ints.
    """
    errors = MazeValidator.check_format(maze_matrix)
    if errors:
        return None, None, None, " ".join(errors)
    maze = np.asarray(maze_matrix)
    start, error = normalize_point(start_point, maze.shape, "Start point")
    if error:
        return None, None, None, error
    end, error = normalize_point(end_point, maze.shape, "End point")
    if error:
        return None, None, None, error
    if maze[start] != 0:
        return None, None, None, f"Start point {list(start)} is a wall cell."
    if maze[end] != 0:
        return None, None, None, f"End point {list(end)} is a wall cell."
    return maze, start, end, None


def iter_open_neighbors(open_mask, cell):
    """Yield 4-connected open neighbors of a cell.

    ``open_mask`` is a nested list of booleans (True = open).
    """
    rows = len(open_mask)
    cols = len(open_mask[0])
    row, col = cell
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and open_mask[n_row][n_col]:
            yield (n_row, n_col)


def reconstruct_path(parents, end):
    """Rebuild a [row, col] coordinate list by following parent links."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path
