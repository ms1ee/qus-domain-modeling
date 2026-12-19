"""Depth-first search pathfinder with explicit backtracking."""

import time

import numpy as np

from config import DIRECTIONS, PATH
from algorithms.grid_utils import prepare_search, make_result, path_to_list

ALGORITHM_NAME = "dfs"


def solve_dfs(maze_matrix, start_point, end_point):
    """Find a path using depth-first search with backtracking.

    The current path is kept on a stack; when all neighbours of the top node
    are exhausted the node is popped (backtracking).

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length,
        search_time, error.
    """
    began = time.perf_counter()
    maze, start, end, error = prepare_search(maze_matrix, start_point, end_point)
    if error is not None:
        return make_result(ALGORITHM_NAME, False, [], 0, 0.0, error)

    rows, cols = maze.shape
    visited = np.zeros((rows, cols), dtype=bool)
    visited[start] = True
    explored = 1
    path = [start]
    next_direction = [0]
    found = start == end

    while path and not found:
        r, c = path[-1]
        direction_index = next_direction[-1]
        if direction_index >= len(DIRECTIONS):
            # Dead end: backtrack.
            path.pop()
            next_direction.pop()
            continue
        next_direction[-1] += 1
        dr, dc = DIRECTIONS[direction_index]
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH and not visited[nr, nc]:
            visited[nr, nc] = True
            explored += 1
            path.append((nr, nc))
            next_direction.append(0)
            found = (nr, nc) == end

    elapsed = time.perf_counter() - began
    if found:
        return make_result(ALGORITHM_NAME, True, path_to_list(path), explored, elapsed)
    return make_result(
        ALGORITHM_NAME, False, [], explored, elapsed,
        "no path exists from start_point to end_point",
    )
