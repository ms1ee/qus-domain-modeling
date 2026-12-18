"""Depth-first search pathfinding."""

import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from .common import (
    Point,
    SearchResult,
    open_grid,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Finds a path with an explicit stack; uses parent links to rebuild it.

    The returned path is a valid route but is not guaranteed to be shortest.
    """

    name = "dfs"

    def __init__(self) -> None:
        self.stack: List[Point] = []
        self.visited: Optional[np.ndarray] = None

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        start, end = prepare_search(maze_matrix, start_point, end_point)
        grid = open_grid(maze_matrix)
        rows, cols = np.shape(maze_matrix)
        self.visited = np.zeros((rows, cols), dtype=bool)
        self.stack = [start]
        parent: Dict[Point, Point] = {}
        explored = 0
        found = False

        began = time.perf_counter()
        while self.stack:
            current = self.stack.pop()
            if self.visited[current]:
                continue
            self.visited[current] = True
            explored += 1
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(grid, current):
                if not self.visited[neighbor]:
                    parent[neighbor] = current
                    self.stack.append(neighbor)
        elapsed = time.perf_counter() - began

        path: List[List[int]] = reconstruct_path(parent, start, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
