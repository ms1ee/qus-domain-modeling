"""A* pathfinding with a Manhattan distance heuristic."""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Any, Dict

import numpy as np

from algorithms.common import Cell, manhattan, open_neighbors, reconstruct_path


def solve(maze: np.ndarray, start: Cell, end: Cell) -> Dict[str, Any]:
    """Find an optimal path guided by f = g + h.

    The Manhattan distance is consistent on 4-connected unit-cost grids, so the
    first time the goal is expanded its path is optimal (same length as BFS).
    """
    began = time.perf_counter()
    g_cost = {start: 0}
    parent = {start: None}
    closed = set()
    counter = itertools.count()
    h0 = manhattan(start, end)
    heap = [(h0, h0, next(counter), start)]
    explored = 0
    found = False

    while heap:
        _f, _h, _order, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        if node == end:
            found = True
            break
        for nb in open_neighbors(maze, node):
            if nb in closed:
                continue
            tentative = g_cost[node] + 1
            current = g_cost.get(nb)
            if current is None or tentative < current:
                g_cost[nb] = tentative
                parent[nb] = node
                h = manhattan(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))

    path = reconstruct_path(parent, start, end) if found else []
    return {
        "found_solution": found,
        "path": path,
        "explored_nodes_count": explored,
        "path_length": len(path),
        "search_time": time.perf_counter() - began,
    }
