"""A* pathfinding with a Manhattan-distance heuristic.

The Manhattan distance is consistent on a 4-connected unit-cost grid, so the
closed-set variant of A* returns an optimal path of the same length as BFS
while typically expanding far fewer nodes.
"""

from __future__ import annotations

import heapq
import itertools
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import (
    Coord,
    build_search_result,
    open_mask,
    open_neighbors,
    reconstruct_path,
)


def manhattan(a: Coord, b: Coord) -> int:
    """Manhattan distance between two grid coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix: np.ndarray, start: Coord, end: Coord) -> Dict[str, Any]:
    """Find an optimal path from ``start`` to ``end`` using A*.

    Endpoints must already be validated. Returns the standard search result.
    """
    mask = open_mask(maze_matrix)
    height, width = mask.shape
    closed = np.zeros((height, width), dtype=bool)
    g_score: Dict[Coord, int] = {start: 0}
    parent: Dict[Coord, Optional[Coord]] = {start: None}
    visited_order = []
    counter = itertools.count()
    heap: list = [(manhattan(start, end), manhattan(start, end), next(counter), start)]
    found = False

    began = time.perf_counter()
    while heap:
        _, _, _, node = heapq.heappop(heap)
        if closed[node]:
            continue
        closed[node] = True
        visited_order.append(node)
        if node == end:
            found = True
            break
        base = g_score[node]
        for neighbour in open_neighbors(mask, node):
            if closed[neighbour]:
                continue
            tentative = base + 1
            if tentative < g_score.get(neighbour, float("inf")):
                g_score[neighbour] = tentative
                parent[neighbour] = node
                h_value = manhattan(neighbour, end)
                heapq.heappush(
                    heap,
                    (tentative + h_value, h_value, next(counter), neighbour),
                )
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return build_search_result(found, path, visited_order, closed, elapsed)
