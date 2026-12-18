"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from .common import (
    build_result,
    iter_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)

ALGORITHM_NAME = "bfs"


def solve(maze_matrix, start_point, end_point):
    """Find a shortest path using queue-based breadth-first search."""
    try:
        grid, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return build_result(ALGORITHM_NAME, False, [], 0, 0.0, error=str(exc))

    t0 = time.perf_counter()
    queue = deque([start])
    parents = {start: None}
    explored = 0
    found = False
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in iter_neighbors(grid, node):
            if neighbour not in parents:
                parents[neighbour] = node
                queue.append(neighbour)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parents, end) if found else []
    return build_result(ALGORITHM_NAME, found, path, explored, elapsed)
