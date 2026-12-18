"""Depth-first search pathfinding."""

import time

from algorithms.common import make_result, neighbors, prepare_search, reconstruct_path


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time and error.
    """
    try:
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return make_result(False, [], 0, 0.0, str(exc))

    cells = grid.tolist()
    parents = {}
    stack = [(start, None)]
    explored = 0

    t0 = time.perf_counter()
    while stack:
        node, parent = stack.pop()
        if node in parents:
            continue
        parents[node] = parent
        explored += 1
        if node == end:
            break
        for nb in neighbors(cells, node[0], node[1]):
            if nb not in parents:
                stack.append((nb, node))
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parents, start, end)
    return make_result(bool(path), path, explored, elapsed)
