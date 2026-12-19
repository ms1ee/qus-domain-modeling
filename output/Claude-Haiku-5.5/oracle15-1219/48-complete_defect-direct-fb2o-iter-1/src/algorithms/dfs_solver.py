"""Depth-first search pathfinding."""
from __future__ import annotations

import time
from typing import Any, Dict

from algorithms.common import (
    build_search_result,
    open_neighbors,
    prepare_search_inputs,
    reconstruct_path,
)

ALGORITHM_NAME = "dfs"


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a path using an explicit-stack depth-first search.

    Nodes are marked visited when discovered and parent links are kept so the
    path can be rebuilt. Popping from the stack provides the backtracking.

    Args:
        maze_matrix: Maze matrix (0 = path, 1 = wall).
        start_point: [row, column] start coordinate.
        end_point: [row, column] end coordinate.

    Returns:
        Result dictionary with found_solution, path, explored_nodes_count,
        path_length, search_time and error.

    Raises:
        TypeError, ValueError: If the inputs are invalid.
    """
    open_grid, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    parent = {start: None}
    stack = [start]
    explored = 0
    found = False
    while stack:
        node = stack.pop()
        explored += 1
        if node == end:
            found = True
            break
        for neighbor in open_neighbors(open_grid, node):
            if neighbor not in parent:
                parent[neighbor] = node
                stack.append(neighbor)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return build_search_result(ALGORITHM_NAME, found, path, explored, elapsed)
