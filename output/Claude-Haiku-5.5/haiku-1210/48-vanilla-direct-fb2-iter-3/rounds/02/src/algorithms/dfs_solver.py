"""Depth-first path search with explicit backtracking."""

import time

import numpy as np

from algorithms.common import check_search_inputs, make_result, open_neighbors


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path using a DFS stack; dead ends are popped (backtracking).

    Returns a result dict with keys ``found_solution``, ``path``,
    ``explored_nodes_count``, ``path_length`` and ``search_time``.
    """
    start, end = check_search_inputs(maze_matrix, start_point, end_point)
    maze = maze_matrix

    started = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    visited[start] = True
    path = [start]  # current stack of the DFS path
    explored = 1
    found = False

    while path:
        current = path[-1]
        if current == end:
            found = True
            break
        next_node = None
        for neighbor in open_neighbors(maze, current):
            if not visited[neighbor]:
                next_node = neighbor
                break
        if next_node is None:
            path.pop()  # backtrack out of a dead end
        else:
            visited[next_node] = True
            explored += 1
            path.append(next_node)

    elapsed = time.perf_counter() - started
    return make_result("dfs", found, path, explored, elapsed)
