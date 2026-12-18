"""A* pathfinding with a Manhattan-distance heuristic."""

from __future__ import annotations

import heapq
import itertools
import math
import time
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from algorithms.grid_utils import PATH_VALUE, iter_neighbors, make_search_result, reconstruct_path


def manhattan_distance(a: Sequence[int], b: Sequence[int]) -> int:
    """Manhattan distance heuristic (admissible and consistent on a 4-grid)."""
    return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1]))


def solve_astar(maze_matrix: np.ndarray, start_point: Sequence[int],
                end_point: Sequence[int]) -> Dict[str, Any]:
    """Find an optimal path using A* with a priority queue.

    Ties on f-cost are broken in favour of smaller h-cost, which reduces the
    number of expanded nodes. The returned path is ordered from end to start.
    """
    maze = np.asarray(maze_matrix)
    shape = maze.shape
    start: Tuple[int, int] = (int(start_point[0]), int(start_point[1]))
    end: Tuple[int, int] = (int(end_point[0]), int(end_point[1]))

    closed = np.zeros(shape, dtype=bool)
    g_score: Dict[Tuple[int, int], int] = {start: 0}
    parent: Dict[Tuple[int, int], Any] = {}
    visited_order: List[List[int]] = []
    counter = itertools.count()
    found = False

    h0 = manhattan_distance(start, end)
    heap: List[Tuple[int, int, int, Tuple[int, int]]] = [(h0, h0, next(counter), start)]

    t0 = time.perf_counter()
    while heap:
        _, _, _, node = heapq.heappop(heap)
        if closed[node[0], node[1]]:
            continue
        closed[node[0], node[1]] = True
        visited_order.append([node[0], node[1]])
        if node == end:
            found = True
            break
        g_here = g_score[node]
        for nb in iter_neighbors(node[0], node[1], shape):
            if closed[nb[0], nb[1]] or maze[nb[0], nb[1]] != PATH_VALUE:
                continue
            tentative = g_here + 1
            if tentative < g_score.get(nb, math.inf):
                g_score[nb] = tentative
                parent[nb] = node
                h = manhattan_distance(nb, end)
                heapq.heappush(heap, (tentative + h, h, next(counter), nb))
    elapsed = time.perf_counter() - t0

    path = reconstruct_path(parent, start, end) if found else []
    return make_search_result(found, path, len(visited_order), elapsed, closed, visited_order)
