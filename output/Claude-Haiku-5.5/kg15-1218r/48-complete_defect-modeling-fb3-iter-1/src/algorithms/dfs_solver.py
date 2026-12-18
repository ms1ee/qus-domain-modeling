"""Depth-first search pathfinding."""

from __future__ import annotations

import time
from typing import List, Tuple

import numpy as np

from algorithms.common import (
    SearchResult,
    open_neighbors,
    reconstruct_path,
    to_path_list,
)


class DFSSolver:
    """Finds a path using an explicit stack (depth-first, with backtracking).

    The path is the tree path recorded through parent links, so it is a simple
    path but not necessarily the shortest one.

    Attributes:
        stack: the DFS stack of the last search.
        visited: visit-status matrix of the last search.
    """

    algorithm_name = "dfs"

    def __init__(self) -> None:
        self.stack: List[Tuple[int, int]] = []
        self.visited: np.ndarray | None = None

    def search(
        self,
        maze: np.ndarray,
        start: Tuple[int, int],
        end: Tuple[int, int],
    ) -> SearchResult:
        """Search for a path from start to end in a validated maze."""
        begin = time.perf_counter()
        rows, cols = maze.shape
        visited = np.zeros((rows, cols), dtype=bool)
        parent = {}
        self.visited = visited
        self.stack = [start]
        visited[start] = True

        explored = 0
        found = False
        while self.stack:
            current = self.stack.pop()
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current):
                if not visited[neighbour]:
                    visited[neighbour] = True
                    parent[neighbour] = current
                    self.stack.append(neighbour)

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
