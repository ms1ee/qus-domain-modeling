"""Depth-first search pathfinding."""

import time

import numpy as np

from algorithms.common import (
    MazeError,
    open_neighbors,
    prepare_inputs,
    reconstruct_path,
    solver_result,
)


def dfs_solve(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    Returns:
        dict with success, algorithm, found_solution, path, explored_nodes_count,
        path_length, search_time, error.
    """
    try:
        maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)
    except MazeError as exc:
        return solver_result("dfs", error=str(exc))

    t0 = time.perf_counter()
    parent = {start: None}
    visited = np.zeros(maze.shape, dtype=bool)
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
        for nb in open_neighbors(maze, node[0], node[1]):
            if not visited[nb]:
                if nb not in parent:
                    parent[nb] = node
                stack.append(nb)

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, end) if found else []
    return solver_result("dfs", found, path, explored, elapsed)
