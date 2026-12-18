"""Depth-first search path finding."""

import time
from typing import Any, Dict

from algorithms.search_utils import (
    iter_open_neighbors,
    make_result,
    open_mask,
    reconstruct_path,
    to_point,
)


def solve_dfs(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a path using stack-based depth-first search.

    The explicit stack provides the backtracking behaviour; parent links record
    the search tree so the discovered path can be reconstructed. The path found
    is not guaranteed to be the shortest.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    open_grid = open_mask(maze_matrix)

    began = time.perf_counter()
    parent = {start: None}
    stack = [start]
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for nb in iter_open_neighbors(node, open_grid):
            if nb not in parent:
                parent[nb] = node
                stack.append(nb)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
