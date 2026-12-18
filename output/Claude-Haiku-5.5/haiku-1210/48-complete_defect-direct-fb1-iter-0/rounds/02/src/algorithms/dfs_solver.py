"""Depth-first search pathfinding using an explicit stack."""

import time

from maze_utils import make_solver_result, passable_neighbors, prepare_search, reconstruct_path


def solve(maze_matrix, start_point, end_point):
    """Find a path with DFS.

    The stack provides depth-first expansion and backtracking; parent links are
    recorded so the discovered path can be reconstructed. The path is not guaranteed
    to be shortest.

    Returns:
        dict: algorithm, found_solution, path, explored_nodes_count, path_length,
        search_time, error.
    """
    try:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return make_solver_result("dfs", False, [], 0, 0.0, error=str(exc))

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
        for nb in passable_neighbors(maze, node):
            if nb not in parents:
                parents[nb] = node
                stack.append(nb)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parents, end) if found else []
    return make_solver_result("dfs", found, path, explored, elapsed)
