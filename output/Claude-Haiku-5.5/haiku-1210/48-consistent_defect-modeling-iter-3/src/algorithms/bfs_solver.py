"""Breadth-first search pathfinding with a FIFO queue (shortest path)."""

from __future__ import annotations

import time
from collections import deque
from typing import Deque, Dict, List, Optional

import numpy as np

from maze_utils import Coordinate, open_neighbors, prepare_search, reconstruct_path
from models import SearchResult


class BFSSolver:
    """Finds a shortest path in an unweighted grid."""

    name = "bfs"

    def __init__(self) -> None:
        self.visit_status: Optional[np.ndarray] = None
        self.queue: Deque[Coordinate] = deque()

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult.failure(error)

        began = time.perf_counter()
        self.visit_status = np.zeros(maze_matrix.shape, dtype=bool)
        parent: Dict[Coordinate, Coordinate] = {}
        order: List[List[int]] = []
        self.queue = deque([start])
        self.visit_status[start] = True
        peak = 1
        found = False

        while self.queue:
            node = self.queue.popleft()
            order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            for n_node in open_neighbors(maze_matrix, node):
                if not self.visit_status[n_node]:
                    self.visit_status[n_node] = True
                    parent[n_node] = node
                    self.queue.append(n_node)
            peak = max(peak, len(self.queue) + len(order))

        path_coords = reconstruct_path(parent, start, end) if found else []
        elapsed = time.perf_counter() - began
        return SearchResult(
            path=[[r, c] for r, c in path_coords],
            nodes_explored=len(order),
            search_time=elapsed,
            path_length=max(len(path_coords) - 1, 0),
            found=found,
            visit_order=order,
            peak_memory_entries=peak,
        )
