"""Breadth-first search pathfinder (guaranteed shortest path)."""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Dict

from algorithms.common import (
    build_result,
    open_grid_of,
    open_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find the shortest path using a FIFO queue.

    Returns a dict with found_solution, path (start to end), explored_nodes_count,
    path_length (number of steps), search_time (seconds), visit_order and error.
    """
    began = time.perf_counter()
    try:
        arr, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
    except ValueError as exc:
        return build_result(False, [], 0, time.perf_counter() - began, error=str(exc))

    open_grid = open_grid_of(arr)
    parents = {start: None}
    queue = deque([start])
    visit_order = []
    explored = 0
    found = False

    while queue:
        node = queue.popleft()
        explored += 1
        visit_order.append(node)
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(open_grid, node):
            if neighbour not in parents:
                parents[neighbour] = node
                queue.append(neighbour)

    path = reconstruct_path(parents, end) if found else []
    return build_result(
        found, path, explored, time.perf_counter() - began, visit_order=visit_order
    )
