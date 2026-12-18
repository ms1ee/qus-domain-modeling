"""Depth-first search path finder."""

import time
from typing import Any, Dict

from algorithms.common import build_result, neighbors_of, prepare_search_inputs


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a path using an explicit stack (depth-first search).

    Returns a dict with: found_solution, path, explored_nodes_count,
    path_length (number of moves, -1 if not found), search_time.
    """
    grid, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
    parent = {start: None}
    visited = set()
    stack = [start]
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        if node in visited:
            continue
        visited.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors_of(grid, node):
            if nb not in visited and nb not in parent:
                parent[nb] = node
                stack.append(nb)
    elapsed = time.perf_counter() - t0
    return build_result("dfs", found, parent, end, explored, elapsed)
