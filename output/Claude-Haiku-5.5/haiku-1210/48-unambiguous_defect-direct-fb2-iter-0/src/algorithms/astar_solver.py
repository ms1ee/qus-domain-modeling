"""A* path finding with a Manhattan distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.common import build_result, check_endpoints, neighbors, reconstruct_path


def manhattan(a, b):
    """Manhattan distance between two (row, col) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal shortest path with A*.

    The Manhattan heuristic is consistent on a unit-cost grid, so the result
    has the same length as BFS while typically exploring fewer nodes.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length and search_time.

    Raises ValueError for invalid endpoints.
    """
    maze = np.asarray(maze_matrix)
    start, end = check_endpoints(maze, start_point, end_point)

    t0 = time.perf_counter()
    counter = itertools.count()
    g_score = {start: 0}
    parent = {}
    closed = set()
    heap = [(manhattan(start, end), next(counter), start)]
    explored = 0
    found = False

    while heap:
        _, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in neighbors(maze, node[0], node[1]):
            if nb in closed:
                continue
            tentative = g_score[node] + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                f_score = tentative + manhattan(nb, end)
                heapq.heappush(heap, (f_score, next(counter), nb))

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - t0)
