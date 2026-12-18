"""A* pathfinding with the Manhattan distance heuristic."""
from __future__ import annotations

import heapq
import itertools
import time
from typing import Dict, List, Tuple

import numpy as np

from algorithms.common import (
    PathResult,
    check_maze_matrix,
    check_point_on_path,
    open_neighbors,
    reconstruct_path,
)


def manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    """Manhattan distance between two grid cells (admissible for unit steps)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix, start_point, end_point) -> PathResult:
    """Find an optimal path with A* search.

    The Manhattan heuristic is admissible and consistent on a 4-connected
    unit-cost grid, so the returned path is optimal (same length as BFS).

    Returns:
        PathResult with the optimal path as [row, col] coordinates.

    Raises:
        TypeError, ValueError: On invalid maze or endpoints.
    """
    maze = check_maze_matrix(maze_matrix)
    start = tuple(check_point_on_path(maze, start_point, "start_point"))
    end = tuple(check_point_on_path(maze, end_point, "end_point"))

    began = time.perf_counter()
    closed = np.zeros(maze.shape, dtype=np.uint8)
    g_cost: Dict[Tuple[int, int], int] = {start: 0}
    parent: Dict[Tuple[int, int], Tuple[int, int]] = {}
    counter = itertools.count()
    h_start = manhattan(start, end)
    # Heap entries: (f, h, tie-breaker, node); lower h breaks f ties.
    heap: List[Tuple[int, int, int, Tuple[int, int]]] = [
        (h_start, h_start, next(counter), start)
    ]
    explored = 0
    found = False

    while heap:
        _, _, _, node = heapq.heappop(heap)
        if closed[node]:
            continue
        closed[node] = 1
        explored += 1
        if node == end:
            found = True
            break
        next_cost = g_cost[node] + 1
        for n_row, n_col in open_neighbors(maze, node[0], node[1]):
            neighbour = (n_row, n_col)
            if closed[n_row, n_col]:
                continue
            if neighbour not in g_cost or next_cost < g_cost[neighbour]:
                g_cost[neighbour] = next_cost
                parent[neighbour] = node
                h_value = manhattan(neighbour, end)
                heapq.heappush(
                    heap,
                    (next_cost + h_value, h_value, next(counter), neighbour),
                )

    elapsed = time.perf_counter() - began
    if not found:
        return PathResult([], explored, elapsed, 0, False, closed)
    path = reconstruct_path(parent, start, end)
    return PathResult(path, explored, elapsed, len(path), True, closed)
