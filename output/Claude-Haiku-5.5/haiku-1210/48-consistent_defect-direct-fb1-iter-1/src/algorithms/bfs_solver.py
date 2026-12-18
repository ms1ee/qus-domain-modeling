"""Breadth-first search pathfinding; guarantees the shortest path."""

import time
from collections import deque

from algorithms.common import (
    make_result,
    open_neighbors,
    prepare_solver_input,
    reconstruct_path,
)


def solve_bfs(maze_matrix, start_point, end_point) -> dict:
    """Find the shortest path from start to end using breadth-first search.

    Returns:
        dict with found_solution, path ([row, col] list from start to end),
        explored_nodes_count, path_length, search_time, visited_order, error.
    """
    maze, start, end = prepare_solver_input(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    parents = {start: None}
    queue = deque([start])
    visit_order = []
    found = False

    while queue:
        cell = queue.popleft()
        visit_order.append(cell)
        if cell == end:
            found = True
            break
        for nb in open_neighbors(maze, cell):
            if nb not in parents:
                parents[nb] = cell
                queue.append(nb)

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parents, start, end) if found else []
    return make_result(found, path, len(visit_order), elapsed, visit_order)
