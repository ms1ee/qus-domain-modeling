"""Breadth-first search pathfinding (shortest path on unweighted grids)."""
from __future__ import annotations

import time
from collections import deque
from typing import Any, Dict

from algorithms.common import (
    build_search_result,
    open_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)

ALGORITHM_NAME = "bfs"


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find the shortest path using a FIFO queue.

    Args:
        maze_matrix: Maze matrix (0 = path, 1 = wall).
        start_point: [row, column] start coordinate.
        end_point: [row, column] end coordinate.

    Returns:
        Result dictionary with found_solution, path (shortest), explored_nodes_count,
        path_length, search_time and error.

    Raises:
        TypeError, ValueError: If the inputs are invalid.
    """
    open_grid, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    parent = {start: None}
    queue = deque([start])
    explored = 0
    found = False
    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            found = True
            break
        for neighbor in open_neighbors(open_grid, node):
            if neighbor not in parent:
                parent[neighbor] = node
                queue.append(neighbor)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return build_search_result(ALGORITHM_NAME, found, path, explored, elapsed)
