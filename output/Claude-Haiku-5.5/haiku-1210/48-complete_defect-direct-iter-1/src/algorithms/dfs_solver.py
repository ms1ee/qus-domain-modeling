"""Depth-first search pathfinding."""

import time

import numpy as np

from algorithms.common import (
    check_solver_inputs,
    error_solver_result,
    make_solver_result,
    passable_neighbors,
    reconstruct_path,
)

ALGORITHM = "dfs"


def dfs_solve(maze_matrix, start_point, end_point):
    """Find a path using an explicit-stack depth-first search.

    Returns:
        dict with found_solution, path ([row, col] list), explored_nodes_count,
        path_length (number of steps), search_time, error.
    """
    try:
        maze, start, end = check_solver_inputs(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return error_solver_result(ALGORITHM, str(exc))

    t0 = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    parent = {start: None}
    stack = [start]
    explored = 0
    found = False

    while stack:
        node = stack.pop()
        if visited[node]:
            continue
        visited[node] = True
        explored += 1
        if node == end:
            found = True
            break
        for nb in passable_neighbors(maze, node):
            if not visited[nb] and nb not in parent:
                parent[nb] = node
                stack.append(nb)

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, end) if found else []
    return make_solver_result(ALGORITHM, found, path, explored, elapsed)
