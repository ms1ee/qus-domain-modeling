"""Shared grid helpers used by the pathfinding algorithms."""

import numpy as np

from config import DIRECTIONS, PATH
from maze_validator import check_matrix, check_point


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs.

    Returns:
        (maze, start, end, error). On failure maze/start/end are None and
        error is a message; on success error is None.
    """
    errors = check_matrix(maze_matrix)
    if errors:
        return None, None, None, errors[0]
    maze = np.asarray(maze_matrix)
    if start_point is None:
        return None, None, None, "start_point is required"
    if end_point is None:
        return None, None, None, "end_point is required"
    start, error = check_point(maze, start_point, "start_point")
    if error is not None:
        return None, None, None, error
    end, error = check_point(maze, end_point, "end_point")
    if error is not None:
        return None, None, None, error
    return maze, start, end, None


def make_result(algorithm, found, path, explored, search_time, error=None):
    """Build the standard result dictionary returned by every solver."""
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(search_time),
        "error": error,
    }


def path_to_list(nodes):
    """Convert (row, col) tuples to a list of [row, col] lists."""
    return [[int(r), int(c)] for r, c in nodes]


def reconstruct_path(parents, end):
    """Rebuild a path from a parent dictionary ending at end."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def open_neighbors(maze, node):
    """Yield in-bounds open 4-neighbours of node."""
    rows, cols = maze.shape
    r, c = node
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            yield (nr, nc)


def manhattan(a, b):
    """Manhattan distance between two (row, col) coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
