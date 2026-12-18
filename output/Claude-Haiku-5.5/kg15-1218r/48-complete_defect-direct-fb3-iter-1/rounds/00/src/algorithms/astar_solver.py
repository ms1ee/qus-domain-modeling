"""A* pathfinding with Manhattan distance heuristic."""

import heapq
import itertools
import time

from grid_utils import build_result, iter_open_neighbors, reconstruct_path


def manhattan(a, b):
    """Manhattan distance heuristic between two [row, col] points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze, start, end):
    """Find an optimal path with A* search.

    Returns:
        dict with found_solution, path, explored_nodes_count, path_length, search_time.
    """
    began = time.perf_counter()
    g_score = {start: 0}
    parent = {}
    closed = set()
    counter = itertools.count()
    h_start = manhattan(start, end)
    # Heap entries: (f, h, tie-breaker, node)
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
        for nb in iter_open_neighbors(maze, current):
            if nb in closed:
                continue
            tentative = g_score[current] + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = current
                h = manhattan(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))

    path = reconstruct_path(parent, start, end) if found else []
    return build_result(found, path, explored, time.perf_counter() - began)
