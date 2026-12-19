"""Depth-first search pathfinding."""
from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import (
    Coord,
    SearchResult,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Stack-based depth-first search with parent links for backtracking.

    Attributes
    ----------
    stack : list
        Pending ``(node, parent)`` entries.
    visited : numpy.ndarray
        Boolean visit matrix of the last search.
    """

    def __init__(self) -> None:
        self.stack: List[Tuple[Coord, Optional[Coord]]] = []
        self.visited: Optional[np.ndarray] = None

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for a path; the returned path runs from start to end."""
        try:
            _, open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return SearchResult(error=str(exc))

        self.visited = np.zeros(open_mask.shape, dtype=bool)
        parent: Dict[Coord, Optional[Coord]] = {}
        visited_order: List[Coord] = []
        self.stack = [(start, None)]
        peak = 1
        found = False

        began = time.perf_counter()
        while self.stack:
            node, from_node = self.stack.pop()
            if self.visited[node]:
                continue
            self.visited[node] = True
            parent[node] = from_node
            visited_order.append(node)
            if node == end:
                found = True
                break
            for neighbor in open_neighbors(node, open_mask):
                if not self.visited[neighbor]:
                    self.stack.append((neighbor, node))
            peak = max(peak, len(self.stack))
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=len(visited_order),
            search_time=elapsed,
            path_length=len(path),
            found_solution=found,
            visited_order=visited_order,
            peak_frontier_size=peak,
        )
