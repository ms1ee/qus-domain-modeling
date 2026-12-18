"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import open_neighbors, prepare_search, reconstruct_path


def bfs_solve(maze_matrix, start_point, end_point):
    """Find a shortest path using a FIFO queue.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and algorithm.
    """
    _, grid, start, end = prepare_search(maze_matrix, start_point, end_point)

    t0 = time.perf_counter()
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
        for nb in open_neighbors(grid, node):
            if nb not in parents:
                parents[nb] = node
                queue.append(nb)

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parents, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path),
        "search_time": elapsed,
        "algorithm": "bfs",
    }
