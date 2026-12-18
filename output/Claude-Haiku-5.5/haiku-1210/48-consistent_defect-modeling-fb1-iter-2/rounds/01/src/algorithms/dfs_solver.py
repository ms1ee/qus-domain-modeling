"""Depth-first search pathfinding.

Uses an explicit stack. Each node stores its discovering parent, so the
recovered path is a continuous sequence of adjacent cells. Backtracking is
implicit: popping from the stack returns the search to the most recent branch.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms.common import (
    Coord,
    build_search_result,
    open_mask,
    open_neighbors,
    reconstruct_path,
)


def solve(maze_matrix: np.ndarray, start: Coord, end: Coord) -> Dict[str, Any]:
    """Find a path from ``start`` to ``end`` using DFS.

    Endpoints must already be validated. Returns the standard search result.
    """
    mask = open_mask(maze_matrix)
    height, width = mask.shape
    visited = np.zeros((height, width), dtype=bool)
    parent: Dict[Coord, Optional[Coord]] = {}
    visited_order = []
    stack: list = [(start, None)]
    found = False

    began = time.perf_counter()
    while stack:
        node, discovered_by = stack.pop()
        if visited[node]:
            continue
        visited[node] = True
        parent[node] = discovered_by
        visited_order.append(node)
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(mask, node):
            if not visited[neighbour]:
                stack.append((neighbour, node))
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return build_search_result(found, path, visited_order, visited, elapsed)
