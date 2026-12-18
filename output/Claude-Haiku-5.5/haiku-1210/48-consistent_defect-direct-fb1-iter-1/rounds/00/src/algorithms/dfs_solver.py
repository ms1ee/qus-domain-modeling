"""Depth-first search pathfinding with an explicit stack and backtracking."""

import time

import numpy as np

from algorithms.common import (
    make_result,
    neighbors,
    prepare_solver_input,
    reconstruct_path,
)
from config import PATH_VALUE


def solve_dfs(maze_matrix, start_point, end_point) -> dict:
    """Find a path from start to end using depth-first search.

    Returns:
        dict with found_solution, path ([row, col] list from start to end),
        explored_nodes_count, path_length, search_time, visited_order, error.
    """
    maze, start, end = prepare_solver_input(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    visited = np.zeros(maze.shape, dtype=bool)
    parents = {}
    visit_order = []
    stack = [(start, None)]
    found = False

    while stack:
        cell, parent = stack.pop()
        if visited[cell]:
            continue
        visited[cell] = True
        parents[cell] = parent
        visit_order.append(cell)
        if cell == end:
            found = True
            break
        for nb in neighbors(maze.shape, cell):
            if maze[nb] == PATH_VALUE and not visited[nb]:
                stack.append((nb, cell))

    elapsed = time.perf_counter() - began
    path = reconstruct_path(parents, start, end) if found else []
    return make_result(found, path, len(visit_order), elapsed, visit_order)
