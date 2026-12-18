"""Breadth-first search path finding (shortest path on unweighted grids)."""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Deque, Dict, Optional, Tuple

import numpy as np

from algorithms.base import SearchResult, neighbors, prepare_search, reconstruct_path

Node = Tuple[int, int]


class BFSSolver:
    """Finds the shortest path with a FIFO queue.

    Attributes:
        queue: Frontier queue (collections.deque).
        visited: Boolean visit map of the maze shape.
    """

    def __init__(self) -> None:
        self.queue: Deque[Node] = deque()
        self.visited: Optional[np.ndarray] = None

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        """Search for the shortest path from start to end.

        Raises:
            ValueError: If the maze or the endpoints are invalid.
        """
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()
        self.visited = np.zeros(grid.shape, dtype=bool)
        parents: Dict[Node, Optional[Node]] = {start: None}
        self.visited[start] = True
        self.queue = deque([start])
        explored = 0
        found = False
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nxt in neighbors(grid, node):
                if not self.visited[nxt]:
                    self.visited[nxt] = True
                    parents[nxt] = node
                    self.queue.append(nxt)
        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parents, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
            algorithm="bfs",
        )
