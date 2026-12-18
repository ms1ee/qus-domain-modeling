"""Breadth-first search path finding (shortest path on unit-cost grids)."""

import time
from collections import deque
from typing import Any, Dict

from algorithms.search_utils import (
    iter_open_neighbors,
    make_result,
    open_mask,
    reconstruct_path,
    to_point,
)


def solve_bfs(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find the shortest path using queue-based breadth-first search.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    open_grid = open_mask(maze_matrix)

    began = time.perf_counter()
    parent = {start: None}
    queue = deque([start])
    explored = 0
    found = False
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for nb in iter_open_neighbors(node, open_grid):
            if nb not in parent:
                parent[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
