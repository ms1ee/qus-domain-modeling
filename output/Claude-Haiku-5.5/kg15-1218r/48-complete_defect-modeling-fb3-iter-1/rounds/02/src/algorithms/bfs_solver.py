"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

from __future__ import annotations

import time
from collections import deque
from typing import Deque, Tuple

import numpy as np

from algorithms.common import (
    SearchResult,
    open_neighbors,
    reconstruct_path,
    to_path_list,
)


class BFSSolver:
    """Finds a shortest path using a FIFO queue.

    Attributes:
        queue: the BFS queue of the last search.
        visited: visit-status matrix of the last search.
    """

    algorithm_name = "bfs"

    def __init__(self) -> None:
        self.queue: Deque[Tuple[int, int]] = deque()
        self.visited: np.ndarray | None = None

    def search(
        self,
        maze: np.ndarray,
        start: Tuple[int, int],
        end: Tuple[int, int],
    ) -> SearchResult:
        """Search for a shortest path from start to end in a validated maze."""
        begin = time.perf_counter()
        rows, cols = maze.shape
        visited = np.zeros((rows, cols), dtype=bool)
        parent = {}
        self.visited = visited
        self.queue = deque([start])
        visited[start] = True

        explored = 0
        found = False
        while self.queue:
            current = self.queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current):
                if not visited[neighbour]:
                    visited[neighbour] = True
                    parent[neighbour] = current
                    self.queue.append(neighbour)

        elapsed = time.perf_counter() - begin
        if not found:
            return SearchResult(path=[], nodes_explored=explored, search_time=elapsed,
                                path_length=0, found=False)
        path = reconstruct_path(parent, start, end)
        return SearchResult(
            path=to_path_list(path),
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=True,
        )
