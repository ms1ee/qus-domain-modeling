"""A* pathfinding with the Manhattan distance heuristic."""

import heapq
import itertools
import time

from .common import (
    build_result,
    iter_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)

ALGORITHM_NAME = "astar"


def manhattan_distance(a, b):
    """Admissible and consistent heuristic for 4-connected unit-cost grids."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point):
    """Find an optimal path using A* search with a closed set."""
    try:
        grid, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return build_result(ALGORITHM_NAME, False, [], 0, 0.0, error=str(exc))

    t0 = time.perf_counter()
    counter = itertools.count(1)
    heap = [(manhattan_distance(start, end), 0, next(counter), start)]
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    explored = 0
    found = False
    while heap:
        _f, g, _tie, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for neighbour in iter_neighbors(grid, node):
            if neighbour in closed:
                continue
            new_g = g + 1
            if new_g < g_score.get(neighbour, float("inf")):
                g_score[neighbour] = new_g
                parents[neighbour] = node
                f = new_g + manhattan_distance(neighbour, end)
                heapq.heappush(heap, (f, new_g, next(counter), neighbour))
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parents, end) if found else []
    return build_result(ALGORITHM_NAME, found, path, explored, elapsed)
