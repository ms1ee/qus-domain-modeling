"""Breadth-first search pathfinding.

Explores the maze level by level with a FIFO queue, so the first time the
goal is dequeued the recovered path is guaranteed to be a shortest one.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import (
    Coord,
    build_search_result,
    open_mask,
    open_neighbors,
    reconstruct_path,
)


def solve(maze_matrix: np.ndarray, start: Coord, end: Coord) -> Dict[str, Any]:
    """Find a shortest path from ``start`` to ``end`` using BFS.

    Endpoints must already be validated. Returns the standard search result.
    """
    mask = open_mask(maze_matrix)
    height, width = mask.shape
    visited = np.zeros((height, width), dtype=bool)
    parent: Dict[Coord, Optional[Coord]] = {start: None}
    visited_order = []
    queue = deque([start])
    visited[start] = True
    found = False

    began = time.perf_counter()
    while queue:
        node = queue.popleft()
        visited_order.append(node)
        if node == end:
            found = True
            break
        for neighbour in open_neighbors(mask, node):
            if not visited[neighbour]:
                visited[neighbour] = True
                parent[neighbour] = node
                queue.append(neighbour)
    elapsed = time.perf_counter() - began

    path = reconstruct_path(parent, end) if found else []
    return build_search_result(found, path, visited_order, visited, elapsed)
