"""Depth-first search pathfinding with backtracking.

The returned path is the full visiting trail: every move, including the
backtracking steps, so consecutive coordinates are always adjacent. The
path_length reported is the length of the final simple start-to-end route.
"""

import time

import numpy as np

from algorithms.common import check_search_inputs, make_search_result, open_neighbors

ALGORITHM = "dfs"


def solve(maze_matrix, start_point, end_point):
    """Search for a path with an explicit stack.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time, error.
    """
    began = time.perf_counter()
    error, start, end = check_search_inputs(maze_matrix, start_point, end_point)
    if error is not None:
        return make_search_result(ALGORITHM, False, [], 0,
                                  time.perf_counter() - began, 0, error)

    visited = np.zeros(maze_matrix.shape, dtype=bool)
    visited[start] = True
    stack = [start]                                   # current simple route
    neighbour_lists = [open_neighbors(maze_matrix, *start)]
    cursors = [0]
    trail = [start]                                   # visiting order with backtracks
    explored = 1
    found = start == end

    while stack and not found:
        neighbours = neighbour_lists[-1]
        advanced = False
        while cursors[-1] < len(neighbours):
            candidate = neighbours[cursors[-1]]
            cursors[-1] += 1
            if not visited[candidate]:
                visited[candidate] = True
                explored += 1
                stack.append(candidate)
                neighbour_lists.append(open_neighbors(maze_matrix, *candidate))
                cursors.append(0)
                trail.append(candidate)
                advanced = True
                break
        if advanced:
            found = stack[-1] == end
            continue
        # Dead end: backtrack to the parent.
        stack.pop()
        neighbour_lists.pop()
        cursors.pop()
        if stack:
            trail.append(stack[-1])

    elapsed = time.perf_counter() - began
    if found:
        return make_search_result(ALGORITHM, True, trail, explored, elapsed, len(stack))
    return make_search_result(ALGORITHM, False, trail, explored, elapsed, 0)
