"""Shared helpers for the maze search algorithms.

Coordinates are (row, column) tuples internally and are converted to
[row, column] lists in the public results.
"""

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def iter_neighbors(node, shape):
    """Yield the four orthogonal neighbours of ``node`` that lie inside ``shape``."""
    row, col = node
    rows, cols = shape
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            yield (n_row, n_col)


def reconstruct_path(parent, end):
    """Rebuild a path from the parent map.

    Returns:
        list[list[int]]: Coordinates ordered from ``end`` back to the start.
    """
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    return path


def build_result(found, path, visited_order, explored, elapsed):
    """Assemble the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "visited_order": [[int(a), int(b)] for a, b in visited_order],
    }
