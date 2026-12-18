"""Depth-first search pathfinding."""

import time

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with an explicit-stack depth-first search.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length, search_time and error.
    """
    try:
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_result(error=str(exc))

    began = time.perf_counter()
    parent = {start: None}
    stack = [start]
    explored = 0
    found = False

    while stack:
        node = stack.pop()  # backtracking happens naturally when neighbours run out
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(grid, node):
            if neighbour not in parent:
                parent[neighbour] = node
                stack.append(neighbour)

    elapsed = time.perf_counter() - began
    if not found:
        return make_result(False, [], explored, elapsed)
    return make_result(True, reconstruct_path(parent, end), explored, elapsed)
