"""A* pathfinder with a Manhattan-distance heuristic."""

from __future__ import annotations

import heapq
import time
from typing import Any, Dict, List, Tuple

from algorithms.common import (
    build_result,
    manhattan,
    open_grid_of,
    open_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find an optimal path with A* (Manhattan heuristic is consistent on grids).

    Returns a dict with found_solution, path (start to end), explored_nodes_count,
    path_length (number of steps), search_time (seconds), visit_order and error.
    """
    began = time.perf_counter()
    try:
        arr, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return build_result(False, [], 0, time.perf_counter() - began, error=str(exc))

    open_grid = open_grid_of(arr)
    g_score = {start: 0}
    parents = {start: None}
    closed = set()
    heap: List[Tuple[int, int, Tuple[int, int]]] = [(manhattan(start, end), 0, start)]
    visit_order = []
    explored = 0
    found = False

    while heap:
        _, neg_g, node = heapq.heappop(heap)
        if node in closed:
            continue
        closed.add(node)
        explored += 1
        visit_order.append(node)
        if node == end:
            found = True
            break
        g_here = g_score[node]
        for neighbour in open_neighbors(open_grid, node):
            if neighbour in closed:
                continue
            tentative = g_here + 1
            if neighbour not in g_score or tentative < g_score[neighbour]:
                g_score[neighbour] = tentative
                parents[neighbour] = node
                priority = tentative + manhattan(neighbour, end)
                heapq.heappush(heap, (priority, -tentative, neighbour))

    path = reconstruct_path(parents, end) if found else []
    return build_result(
        found, path, explored, time.perf_counter() - began, visit_order=visit_order
    )
