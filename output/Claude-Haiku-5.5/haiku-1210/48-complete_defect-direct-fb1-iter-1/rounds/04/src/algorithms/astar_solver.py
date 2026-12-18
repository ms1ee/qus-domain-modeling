"""A* maze solver with a Manhattan distance heuristic."""

import heapq
import time

import numpy as np

from algorithms.common import (
    build_result,
    open_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


def manhattan_distance(a, b):
    """Manhattan distance heuristic between two [row, col] points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal (shortest) path from start to end using A*.

    Ties on f = g + h are broken in favor of larger g (nodes closer to the
    goal), which keeps the number of expanded nodes low without affecting
    optimality of the returned path.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length, search_time and error.
    """
    began = time.perf_counter()
    start, end, error = validate_search_inputs(maze_matrix, start_point, end_point)
    if error is not None:
        return build_result(False, [], 0, time.perf_counter() - began, error)

    open_mask = np.asarray(maze_matrix) == 0
    g_score = {start: 0}
    parent = {}
    closed = set()
    # Heap entries: (f = g + h, -g, row, col); -g prefers deeper nodes on ties.
    heap = [(manhattan_distance(start, end), 0, start[0], start[1])]
    explored = 0
    found = False

    while heap:
        _, neg_g, row, col = heapq.heappop(heap)
        current = (row, col)
        if current in closed:
            continue
        closed.add(current)
        explored += 1
        if current == end:
            found = True
            break
        g = -neg_g
        for neighbor in open_neighbors(open_mask, row, col):
            if neighbor in closed:
                continue
            tentative = g + 1
            if tentative < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative
                parent[neighbor] = current
                f = tentative + manhattan_distance(neighbor, end)
                heapq.heappush(heap, (f, -tentative, neighbor[0], neighbor[1]))

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - began)
