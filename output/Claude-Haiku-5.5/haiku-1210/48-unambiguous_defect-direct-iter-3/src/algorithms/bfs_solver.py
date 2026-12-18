"""Breadth-first search pathfinding (shortest path on unit-cost grids)."""

import time
from collections import deque

from algorithms.grid_utils import (
    PATH_VALUE,
    build_search_result,
    iter_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


def bfs_solve(maze_matrix, start_point, end_point):
    """Find the shortest path with queue-based breadth-first search.

    Returns:
        dict with algorithm, found_solution, path, explored_nodes_count,
        path_length, search_time and error.

    Raises:
        TypeError / ValueError for invalid maze or points.
    """
    grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    queue = deque([start])
    parent = {start: None}
    explored = 0
    found = False
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for neighbor in iter_neighbors(grid.shape, node):
            if neighbor not in parent and grid[neighbor] == PATH_VALUE:
                parent[neighbor] = node
                queue.append(neighbor)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, start, end) if found else []
    return build_search_result("bfs", found, path, explored, elapsed)
