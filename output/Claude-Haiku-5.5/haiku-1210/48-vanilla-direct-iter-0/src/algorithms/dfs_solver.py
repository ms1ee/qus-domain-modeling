"""Depth-first search pathfinding."""

import time

from algorithms.common import (
    failure_result,
    make_result,
    neighbors,
    prepare_search,
    reconstruct_path,
)


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path with stack-based depth-first search.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length and search_time (plus error on failure).
    """
    try:
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return failure_result(str(exc))

    t_begin = time.perf_counter()
    rows, cols = grid.shape
    cells = grid.tolist()

    parent = {start: None}
    visited = {start}
    stack = [start]
    explored = 0
    found = False

    while stack:
        current = stack.pop()
        explored += 1
        if current == end:
            found = True
            break
        for n_row, n_col in neighbors(rows, cols, current[0], current[1]):
            if (n_row, n_col) not in visited and cells[n_row][n_col] == 0:
                visited.add((n_row, n_col))
                parent[(n_row, n_col)] = current
                stack.append((n_row, n_col))

    elapsed = time.perf_counter() - t_begin
    path = reconstruct_path(parent, end) if found else []
    return make_result(found, path, explored, elapsed)
