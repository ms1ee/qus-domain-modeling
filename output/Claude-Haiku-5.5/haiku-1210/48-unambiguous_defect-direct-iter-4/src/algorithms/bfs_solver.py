"""Breadth-first search path finder (guarantees the shortest path)."""

import time
from collections import deque
from typing import Any, Dict

from algorithms.common import build_result, neighbors_of, prepare_search_inputs


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find the shortest path using a FIFO queue.

    Returns a dict with: found_solution, path, explored_nodes_count,
    path_length (number of moves, -1 if not found), search_time.
    """
    grid, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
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
        for nb in neighbors_of(grid, node):
            if nb not in parent:
                parent[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0
    return build_result("bfs", found, parent, end, explored, elapsed)
