"""Depth-first search pathfinding (stack based)."""

import time
from typing import Any, Dict

from algorithms.grid_utils import (
    build_search_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_dfs(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a path with depth-first search.

    Returns a dict with found_solution, path, explored_nodes_count,
    search_time and path_length (number of steps).
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    stack = [(start, None)]  # (node, parent)
    parents = {}
    explored = 0
    found = False
    while stack:
        node, parent = stack.pop()
        if node in parents:
            continue
        parents[node] = parent
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(maze, node):
            if nb not in parents:
                stack.append((nb, node))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parents, end) if found else []
    return build_search_result(found, path, explored, elapsed)
