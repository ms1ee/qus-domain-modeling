"""A* pathfinder with Manhattan-distance heuristic; returns optimal paths."""

import heapq
import itertools
import time

from algorithms.common import (
    build_search_result,
    open_grid_of,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


def manhattan(a, b) -> int:
    """Manhattan distance heuristic (admissible and consistent on unit-cost grids)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point) -> dict:
    """Find an optimal path with A*.

    Returns a dict with keys: ``found_solution``, ``path`` (list of [row, col]),
    ``explored_nodes_count``, ``path_length`` and ``search_time``.
    """
    maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    open_grid = open_grid_of(maze)

    begin = time.perf_counter()
    counter = itertools.count()
    open_heap = [(manhattan(start, end), 0, next(counter), start)]
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    explored = 0
    found = False
    while open_heap:
        _, g_cost, _, node = heapq.heappop(open_heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(open_grid, node):
            tentative = g_cost + 1
            if nb not in closed and (nb not in g_score or tentative < g_score[nb]):
                g_score[nb] = tentative
                parent[nb] = node
                heapq.heappush(
                    open_heap,
                    (tentative + manhattan(nb, end), tentative, next(counter), nb),
                )
    elapsed = time.perf_counter() - begin

    path = reconstruct_path(parent, end) if found else []
    return build_search_result(found, path, explored, elapsed)
