"""Depth-first search pathfinding."""

import time
from typing import Any, Dict

from algorithms.common import build_result, neighbors, prepare_search, reconstruct_path


def solve_dfs(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a path with stack-based depth-first search.

    The stack provides backtracking: dead ends are popped and the search
    resumes from the most recently discovered branch. Parent links recorded
    when nodes are discovered give the path back to the start.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time (seconds) and error (None on success).
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
    stack = [start]
    parents = {start: None}
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors(maze, node):
            if nb not in parents:
                parents[nb] = node
                stack.append(nb)
    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parents, end) if found else []
    return build_result(found, path, explored, elapsed)
