"""A* pathfinding with a Manhattan distance heuristic."""

from __future__ import annotations

import heapq
import itertools
import time
from typing import Any

from algorithms.common import make_result, open_neighbors, prepare_search, reconstruct_path


def manhattan(a, b) -> int:
    """Manhattan distance between two [row, col] coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve_astar(maze_matrix: Any, start_point: Any, end_point: Any) -> dict:
    """Find an optimal path using A* with the Manhattan heuristic.

    The heuristic is admissible and consistent on a 4-connected unit-cost grid,
    so the returned path has the same length as BFS. Heap entries are ordered by
    f = g + h, with ties broken in favour of larger g (deeper nodes).

    Returns a dict with keys: algorithm, found_solution, path, explored_nodes_count,
    path_length (number of steps), search_time (seconds), error.
    Raises ValueError for invalid inputs.
    """
    grid, rows, cols, start, end = prepare_search(maze_matrix, start_point, end_point)
    s = (start[0], start[1])
    target = (end[0], end[1])

    t0 = time.perf_counter()
    counter = itertools.count()
    g_score = {s: 0}
    parent = {}
    closed = set()
    heap = [(manhattan(s, target), 0, next(counter), s)]
    explored = 0
    found = False

    while heap:
        _f, _neg_g, _, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == target:
            found = True
            break
        g_here = g_score[node]
        for nb in open_neighbors(node[0], node[1], grid, rows, cols):
            if nb in closed:
                continue
            tentative = g_here + 1
            if tentative < g_score.get(nb, float("inf")):
                g_score[nb] = tentative
                parent[nb] = node
                f = tentative + manhattan(nb, target)
                heapq.heappush(heap, (f, -tentative, next(counter), nb))

    elapsed = time.perf_counter() - t0
    path = reconstruct_path(parent, s, target) if found else []
    return make_result("astar", found, path, explored, elapsed)
