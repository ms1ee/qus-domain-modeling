"""Depth-first search path finding.

Uses an explicit stack. Parent links recorded when nodes are discovered
allow the path to be reconstructed; popping from the stack implements
backtracking. Fast on single-path mazes with modest memory usage, but the
returned path is not guaranteed to be the shortest.
"""

import time

from algorithms.common import iter_neighbors, make_result, prepare_search, reconstruct_path


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path from start to end with depth-first search.

    Returns:
        dict: found_solution, path, explored_nodes_count, path_length, search_time.

    Raises:
        ValueError: If inputs are invalid.
    """
    grid, rows, cols, start, end = prepare_search(maze_matrix, start_point, end_point)
    began = time.perf_counter()

    parents = {start: None}
    stack = [start]
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for nb in iter_neighbors(grid, rows, cols, node):
            if nb not in parents:
                parents[nb] = node
                stack.append(nb)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parents, end) if found else []
    return make_result(found, path, explored, elapsed)
