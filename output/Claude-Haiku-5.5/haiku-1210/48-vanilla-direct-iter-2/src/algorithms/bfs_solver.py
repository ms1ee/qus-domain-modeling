"""Breadth-first search pathfinder; guarantees the shortest path in unit-cost mazes."""

import time
from collections import deque

from algorithms.common import (
    build_search_result,
    open_grid_of,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve(maze_matrix, start_point, end_point) -> dict:
    """Find the shortest path with BFS.

    Returns a dict with keys: ``found_solution``, ``path`` (list of [row, col]),
    ``explored_nodes_count``, ``path_length`` and ``search_time``.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    open_grid = open_grid_of(maze)

    begin = time.perf_counter()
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
        for nb in open_neighbors(open_grid, node):
            if nb not in parent:
                parent[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - begin

    path = reconstruct_path(parent, end) if found else []
    return build_search_result(found, path, explored, elapsed)
