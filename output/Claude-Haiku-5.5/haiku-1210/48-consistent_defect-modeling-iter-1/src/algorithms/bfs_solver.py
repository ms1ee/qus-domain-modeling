"""Breadth-first search pathfinder that returns the shortest path."""

from __future__ import annotations

import time
from collections import deque
from typing import Deque, Dict, Optional

from algorithms.base_solver import (
    Coordinate,
    SearchResult,
    open_neighbors,
    reconstruct_path,
    validate_inputs,
)


class BFSSolver:
    """Breadth-first search; guarantees the shortest path on unweighted grids."""

    ALGORITHM_NAME = "BFS"

    def __init__(self) -> None:
        self.algorithm_name = self.ALGORITHM_NAME
        self.queue: Deque[Coordinate] = deque()

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for the shortest path from start to end."""
        error, start, end = validate_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        mask = maze_matrix == 0
        parent: Dict[Coordinate, Optional[Coordinate]] = {start: None}
        self.queue = deque([start])
        explored = 0
        found = start == end

        began = time.perf_counter()
        while self.queue and not found:
            current = self.queue.popleft()
            explored += 1
            for neighbor in open_neighbors(mask, current):
                if neighbor in parent:
                    continue
                parent[neighbor] = current
                if neighbor == end:
                    found = True
                    break
                self.queue.append(neighbor)
        elapsed = time.perf_counter() - began

        if not found:
            return SearchResult(
                nodes_explored=explored,
                search_time=elapsed,
                error="No path found between start and end points",
            )
        path = reconstruct_path(parent, end)
        return SearchResult(
            path=[[r, c] for r, c in path],
            nodes_explored=max(explored, 1),
            search_time=elapsed,
            path_length=len(path) - 1,
            found_solution=True,
        )
