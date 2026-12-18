"""A* pathfinding with the Manhattan distance heuristic.

Manhattan distance is admissible and consistent for unit-cost 4-neighbour
moves, so the first time the goal is expanded the path is optimal.
"""

import heapq
import itertools
import time

from algorithms.common import (check_search_inputs, make_search_result,
                               open_neighbors, reconstruct_path)

ALGORITHM = "astar"


def manhattan(a, b):
    """Manhattan distance between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path using a priority queue.

    Returns:
        dict with found_solution, path (start to end), explored_nodes_count,
        path_length, search_time, error.
    """
    began = time.perf_counter()
    error, start, end = check_search_inputs(maze_matrix, start_point, end_point)
    if error is not None:
        return make_search_result(ALGORITHM, False, [], 0,
                                  time.perf_counter() - began, 0, error)

    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    start_h = manhattan(start, end)
    heap = [(start_h, start_h, next(counter), start)]
    explored = 0
    found = False

    while heap:
        _, _, _, current = heapq.heappop(heap)
        if current in closed:
            continue
        closed.add(current)
        explored += 1
        if current == end:
            found = True
            break
        for neighbour in open_neighbors(maze_matrix, *current):
            if neighbour in closed:
                continue
            tentative = g_score[current] + 1
            if tentative < g_score.get(neighbour, float("inf")):
                g_score[neighbour] = tentative
                parent[neighbour] = current
                h_value = manhattan(neighbour, end)
                heapq.heappush(heap, (tentative + h_value, h_value,
                                      next(counter), neighbour))

    elapsed = time.perf_counter() - began
    if found:
        path = reconstruct_path(parent, end)
        return make_search_result(ALGORITHM, True, path, explored, elapsed, len(path))
    return make_search_result(ALGORITHM, False, [start], explored, elapsed, 0)
