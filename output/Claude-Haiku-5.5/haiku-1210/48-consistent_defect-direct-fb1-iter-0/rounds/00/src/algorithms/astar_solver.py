"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

from algorithms._common import (
    build_result,
    iter_neighbors,
    reconstruct_path,
    validate_search_inputs,
)
from config import PATH_VALUE


def heuristic(a, b):
    """Manhattan distance heuristic (admissible and consistent on grids)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix, start_point, end_point):
    """Find an optimal shortest path using A* search.

    Returns a dict with found_solution, path (optimal start->end path),
    solution_path (same), explored_nodes_count (nodes expanded),
    path_length (number of steps) and search_time.
    """
    matrix, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
    shape = matrix.shape
    began = time.perf_counter()

    counter = itertools.count()
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    h_start = heuristic(start, end)
    heap = [(h_start, h_start, next(counter), start)]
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
        g_current = g_score[current]
        for nb in iter_neighbors(current, shape):
            if nb in closed or matrix[nb] != PATH_VALUE:
                continue
            tentative = g_current + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = current
                h_nb = heuristic(nb, end)
                heapq.heappush(heap, (tentative + h_nb, h_nb, next(counter), nb))

    solution = reconstruct_path(parent, end) if found else []
    elapsed = time.perf_counter() - began
    return build_result(found, solution, solution, explored, elapsed)
