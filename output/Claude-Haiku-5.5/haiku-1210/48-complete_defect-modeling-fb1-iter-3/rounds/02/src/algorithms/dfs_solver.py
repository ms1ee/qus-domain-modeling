"""Depth-first search pathfinder using an explicit stack with backtracking."""
from __future__ import annotations

from time import perf_counter
from typing import Dict, List, Optional

import numpy as np

from algorithms.common import (
    Coordinate,
    SearchResult,
    as_maze,
    build_path,
    check_endpoints,
    open_neighbors,
)


class DFSSolver:
    """Finds a path (not necessarily the shortest) using depth-first search."""

    def __init__(self) -> None:
        self.stack: List[Coordinate] = []
        self.visited: Optional[np.ndarray] = None
        self.parents: Dict[Coordinate, Optional[Coordinate]] = {}

    def search(self, maze, start_point, end_point) -> SearchResult:
        """Run DFS from start_point to end_point.

        Returns:
            SearchResult with path, explored node count, time and path length.
        """
        maze = as_maze(maze)
        start, end = check_endpoints(maze, start_point, end_point)

        begin = perf_counter()
        self.visited = np.zeros(maze.shape, dtype=bool)
        self.parents = {start: None}
        self.stack = [start]
        explored = 0
        found = False

        while self.stack:
            node = self.stack.pop()
            if self.visited[node]:
                # Already expanded through another branch: backtrack.
                continue
            self.visited[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze, node):
                if not self.visited[nb] and nb not in self.parents:
                    self.parents[nb] = node
                    self.stack.append(nb)

        elapsed = perf_counter() - begin
        path = build_path(self.parents, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
