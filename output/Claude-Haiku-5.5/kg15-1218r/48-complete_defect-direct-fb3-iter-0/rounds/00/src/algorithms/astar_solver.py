"""A* pathfinding with Manhattan distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from algorithms.common import make_result, open_neighbors, prepare_inputs, reconstruct_path
from config import PATH


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal shortest path with A* search.

    The Manhattan distance is used as heuristic. On a 4-connected unit-cost
    grid it is admissible and consistent, so the returned path is optimal.

    Returns a dict with found_solution, path, explored_nodes_count,
    path_length and search_time. Raises ValueError for invalid inputs.
    """
    maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)
    open_mask = maze == PATH
    rows, cols = maze.shape

    def heuristic(node):
        return abs(node[0] - end[0]) + abs(node[1] - end[1])

    t0 = time.perf_counter()
    g_score = np.full((rows, cols), np.inf)
    closed = np.zeros((rows, cols), dtype=bool)
    parent = {}
    counter = itertools.count()

    g_score[start] = 0.0
    h_start = heuristic(start)
    # Priority queue entries: (f, h, tie-breaker, node)
    heap = [(h_start, h_start, next(counter), start)]
    explored = 0
    found = False
    while heap:
        _, _, _, node = heapq.heappop(heap)
        if closed[node]:
            continue
        closed[node] = True
        explored += 1
        if node == end:
            found = True
            break
        g_node = g_score[node]
        for nb in open_neighbors(open_mask, node):
            if closed[nb]:
                continue
            tentative = g_node + 1.0
            if tentative < g_score[nb]:
                g_score[nb] = tentative
                parent[nb] = node
                h_nb = heuristic(nb)
                heapq.heappush(heap, (tentative + h_nb, h_nb, next(counter), nb))
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, start, end) if found else []
    return make_result(found, path, explored, elapsed)
