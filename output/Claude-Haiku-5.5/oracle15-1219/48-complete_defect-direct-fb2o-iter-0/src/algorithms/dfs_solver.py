"""Depth-first search pathfinding."""

import time

import numpy as np

from .common import iter_neighbors, make_result, prepare_search, reconstruct_path


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    The stack provides backtracking: exhausted branches are popped and the
    search resumes from the most recent unexplored node. The returned path is
    the tree path recorded through parent links, so it is always valid but not
    necessarily the shortest.

    Args:
        maze_matrix: 2D maze (0 = passable, nonzero = wall).
        start_point: ``[row, column]`` start coordinate.
        end_point: ``[row, column]`` end coordinate.

    Returns:
        dict: algorithm, found_solution, path, explored_nodes_count,
        search_time, path_length, error.
    """
    started = time.perf_counter()
    try:
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return make_result("dfs", [], 0, time.perf_counter() - started, str(exc))

    shape = passable.shape
    visited = np.zeros(shape, dtype=bool)
    parents = {start: None}
    visited[start] = True
    stack = [start]
    explored = 0
    reached = False

    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            reached = True
            break
        for nb in iter_neighbors(node, shape):
            if passable[nb] and not visited[nb]:
                visited[nb] = True
                parents[nb] = node
                stack.append(nb)

    path = reconstruct_path(parents, end) if reached else []
    return make_result("dfs", path, explored, time.perf_counter() - started)
