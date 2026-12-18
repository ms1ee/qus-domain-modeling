"""A* path finder with Manhattan-distance heuristic (optimal on 4-connected grids)."""

import heapq
import itertools
import time
from typing import Any, Dict, Tuple

from algorithms.common import build_result, neighbors_of, prepare_search_inputs


def manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    """Manhattan distance heuristic; consistent for unit-cost 4-connected moves."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find an optimal path using a priority queue ordered by f = g + h.

    Ties on f are broken in favour of smaller h (closer to the goal).
    Returns a dict with: found_solution, path, explored_nodes_count,
    path_length (number of moves, -1 if not found), search_time.
    """
    grid, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
    t0 = time.perf_counter()
    counter = itertools.count()
    h_start = manhattan(start, end)
    g_score = {start: 0}
    parent = {start: None}
    closed = set()
    heap = [(h_start, h_start, next(counter), start)]
    explored = 0
    found = False
    while heap:
        _f, _h, _tie, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        g = g_score[node]
        for nb in neighbors_of(grid, node):
            if nb in closed:
                continue
            tentative = g + 1
            if nb not in g_score or tentative < g_score[nb]:
                g_score[nb] = tentative
                parent[nb] = node
                h = manhattan(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))
    elapsed = time.perf_counter() - t0
    return build_result("astar", found, parent, end, explored, elapsed)
