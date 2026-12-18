"""Helpers shared by the pathfinding algorithm modules."""

from config import DIRECTIONS_4, PATH
from maze_validator import check_points, coerce_maze_matrix


def prepare_inputs(maze_matrix, start_point, end_point):
    """Validate a maze and its endpoints.

    Returns ``(maze_array, start_tuple, end_tuple)``. Raises ValueError with a
    descriptive message when any input is invalid.
    """
    arr, errors = coerce_maze_matrix(maze_matrix)
    if errors:
        raise ValueError("; ".join(errors))
    start, end, errors = check_points(arr, start_point, end_point)
    if errors:
        raise ValueError("; ".join(errors))
    return arr, start, end


def open_neighbors(open_mask, node):
    """Yield the 4-connected open neighbours of ``node``."""
    rows, cols = open_mask.shape
    r, c = node
    for dr, dc in DIRECTIONS_4:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_mask[nr, nc]:
            yield (nr, nc)


def reconstruct_path(parent, start, end):
    """Rebuild the path from ``start`` to ``end`` using parent links.

    Returns a list of [row, column] coordinates.
    """
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return [[int(r), int(c)] for r, c in path]


def make_result(found, path, explored, search_time):
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": (len(path) - 1) if found and path else 0,
        "search_time": float(search_time),
    }
