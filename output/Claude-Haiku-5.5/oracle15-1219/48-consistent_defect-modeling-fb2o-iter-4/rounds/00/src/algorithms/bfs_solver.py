"""Breadth-first search pathfinding (shortest path on unweighted grids)."""
from __future__ import annotations

import time
from collections import deque
from typing import Deque, Dict, List, Optional

from algorithms.common import (
    Coord,
    SearchResult,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Queue-based breadth-first search.

    Attributes
    ----------
    queue : collections.deque
        Frontier of nodes waiting to be expanded.
    visited : dict
        Parent links of discovered nodes (also used for visit status).
    """

    def __init__(self) -> None:
        self.queue: Deque[Coord] = deque()
        self.visited: Dict[Coord, Optional[Coord]] = {}

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Find a shortest path; the returned path runs from start to end."""
        try:
            _, open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return SearchResult(error=str(exc))

        self.visited = {start: None}
        self.queue = deque([start])
        visited_order: List[Coord] = []
        peak = 1
        found = False

        began = time.perf_counter()
        while self.queue:
            node = self.queue.popleft()
            visited_order.append(node)
            if node == end:
                found = True
                break
            for neighbor in open_neighbors(node, open_mask):
                if neighbor not in self.visited:
                    self.visited[neighbor] = node
                    self.queue.append(neighbor)
            peak = max(peak, len(self.queue))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(self.visited, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=len(visited_order),
            search_time=elapsed,
            path_length=len(path),
            found_solution=found,
            visited_order=visited_order,
            peak_frontier_size=peak,
        )
