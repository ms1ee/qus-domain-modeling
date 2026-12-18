"""Breadth-first search pathfinder that guarantees the shortest path."""
from __future__ import annotations

from collections import deque
from time import perf_counter
from typing import Deque, Dict, Optional

import numpy as np

from algorithms.common import (
    Coordinate,
    SearchResult,
    as_maze,
    build_path,
    check_endpoints,
    open_neighbors,
)


class BFSSolver:
    """Finds the shortest path (in steps) using breadth-first search."""

    def __init__(self) -> None:
        self.queue: Deque[Coordinate] = deque()
        self.visited: Optional[np.ndarray] = None
        self.parents: Dict[Coordinate, Optional[Coordinate]] = {}

    def search(self, maze, start_point, end_point) -> SearchResult:
        """Run BFS from start_point to end_point."""
        maze = as_maze(maze)
        start, end = check_endpoints(maze, start_point, end_point)

        begin = perf_counter()
        self.visited = np.zeros(maze.shape, dtype=bool)
        self.visited[start] = True
        self.parents = {start: None}
        self.queue = deque([start])
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze, node):
                if not self.visited[nb]:
                    self.visited[nb] = True
                    self.parents[nb] = node
                    self.queue.append(nb)

        elapsed = perf_counter() - begin
        path = build_path(self.parents, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
