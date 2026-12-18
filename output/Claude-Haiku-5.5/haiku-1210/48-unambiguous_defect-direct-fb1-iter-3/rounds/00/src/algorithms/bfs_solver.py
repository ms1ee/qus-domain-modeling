"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from grid_utils import neighbors, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find a shortest path with a queue-based breadth-first search.

    Returns dict: found_solution, path ([[r, c], ...] start to end),
    explored_nodes_count, path_length (cells in path), search_time (seconds).
    """
    started = time.perf_counter()
    start = tuple(start_point)
    end = tuple(end_point)
    parents = {start: None}
    queue = deque([start])
    explored = 0
    found = False
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nxt in neighbors(maze_matrix, node):
            if nxt not in parents:
                parents[nxt] = node
                queue.append(nxt)
    path = reconstruct_path(parents, end) if found else []
    elapsed = time.perf_counter() - started
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }
