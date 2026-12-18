"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

from __future__ import annotations

import time
from collections import deque
from typing import Deque, Dict, Optional

from algorithms.common import (
    Point,
    SearchResult,
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Find the shortest path with a FIFO queue."""

    def __init__(self) -> None:
        self.queue: Deque[Point] = deque()

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search from start to end; the returned path runs from end to start."""
        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        t0 = time.perf_counter()
        parents: Dict[Point, Optional[Point]] = {start: None}
        self.queue = deque([start])
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(maze_matrix, node):
                if neighbour not in parents:
                    parents[neighbour] = node
                    self.queue.append(neighbour)

        elapsed = time.perf_counter() - t0
        if not found:
            return SearchResult(
                nodes_explored=explored,
                search_time=elapsed,
                error="No path exists from start to end",
            )
        path = reconstruct_path(parents, end)
        return make_result(path, explored, elapsed)
