"""Depth-first search pathfinding."""

import time
from typing import Any, Dict

import numpy as np

from algorithms.common import make_result, open_neighbors, reconstruct_path, validate_query
from config import PATH


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a path using stack-based depth-first search.

    Nodes are marked visited when pushed; dead ends are popped (backtracking)
    and the stack resumes from the most recent branch. The path is rebuilt from
    parent links, so it is valid but not necessarily the shortest.

    Returns:
        Dict with found_solution, path, explored_nodes_count, path_length,
        search_time and error.
    """
    start, end, error = validate_query(maze_matrix, start_point, end_point)
    if error:
        return make_result(False, [], 0, 0.0, error)

    open_mask = np.asarray(maze_matrix) == PATH
    visited = np.zeros(open_mask.shape, dtype=bool)  # visit status matrix
    parent = {start: None}
    stack = [start]
    visited[start] = True
    explored = 0
    found = False

    t0 = time.perf_counter()
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(open_mask, node):
            if not visited[nb]:
                visited[nb] = True
                parent[nb] = node
                stack.append(nb)
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
