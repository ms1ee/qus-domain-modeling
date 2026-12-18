"""Depth-first search pathfinding."""

import time

from algorithms.common import (
    make_search_result,
    neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with an explicit-stack depth-first search.

    Returns:
        dict with found_solution, path ([row, col] list), explored_nodes_count,
        path_length (steps) and search_time (seconds).
    Raises:
        ValueError / TypeError on invalid input.
    """
    open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
    if not (open_mask[start] and open_mask[end]):
        return make_search_result(False, [], 0, 0.0)

    shape = open_mask.shape
    began = time.perf_counter()
    stack = [(start, None)]
    parent = {}
    visited = set()
    explored = 0
    found = False

    while stack:
        node, par = stack.pop()
        if node in visited:
            continue
        visited.add(node)
        explored += 1
        if par is not None:
            parent[node] = par
        if node == end:
            found = True
            break
        for nb in neighbors(node, shape):
            if nb not in visited and open_mask[nb]:
                stack.append((nb, node))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parent, start, end) if found else []
    return make_search_result(found, path, explored, elapsed)
