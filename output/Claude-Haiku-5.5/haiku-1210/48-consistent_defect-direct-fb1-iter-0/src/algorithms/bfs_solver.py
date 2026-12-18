"""Breadth-first search pathfinding (guaranteed shortest path)."""

import time
from collections import deque

from algorithms._common import (
    build_result,
    iter_neighbors,
    reconstruct_path,
    validate_search_inputs,
)
from config import PATH_VALUE


def solve_bfs(maze_matrix, start_point, end_point):
    """Find the shortest path with a FIFO queue.

    Returns a dict with found_solution, path (shortest start->end path),
    solution_path (same), explored_nodes_count (nodes dequeued),
    path_length (number of steps) and search_time.
    """
    matrix, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
    shape = matrix.shape
    began = time.perf_counter()

    parent = {start: None}
    queue = deque([start])
    explored = 0
    found = False

    while queue:
        current = queue.popleft()
        explored += 1
        if current == end:
            found = True
            break
        for nb in iter_neighbors(current, shape):
            if nb not in parent and matrix[nb] == PATH_VALUE:
                parent[nb] = current
                queue.append(nb)

    solution = reconstruct_path(parent, end) if found else []
    elapsed = time.perf_counter() - began
    return build_result(found, solution, solution, explored, elapsed)
