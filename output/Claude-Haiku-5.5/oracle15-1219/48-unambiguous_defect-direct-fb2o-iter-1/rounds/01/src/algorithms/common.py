"""Shared helpers for grid-based search algorithms."""

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def build_open_grid(maze_matrix):
    """Return a list-of-lists boolean grid where True marks an open cell."""
    return (maze_matrix == 0).tolist()


def iter_open_neighbors(open_grid, node):
    """Yield 4-connected open neighbours of node as (row, col) tuples."""
    rows = len(open_grid)
    cols = len(open_grid[0])
    r, c = node
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_grid[nr][nc]:
            yield (nr, nc)


def reconstruct_path(parents, start, end):
    """Rebuild the path start -> end from a parent map.

    Returns:
        list of [row, col] lists from start to end (inclusive).
    """
    node = end
    path = [end]
    while node != start:
        node = parents[node]
        path.append(node)
    path.reverse()
    return [[r, c] for r, c in path]


def build_result(found, path, explored, elapsed):
    """Assemble the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }
