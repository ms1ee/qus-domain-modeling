"""Depth-first search pathfinder."""
from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.base import Coord, SearchResult, neighbors, reconstruct_path


class DFSSolver:
    """Finds a path with an explicit stack (depth-first search)."""

    algorithm_name = "dfs"

    def __init__(self) -> None:
        self.visited: Optional[np.ndarray] = None
        self.stack: List[Tuple[Coord, Optional[Coord]]] = []
        self.parent: Dict[Coord, Optional[Coord]] = {}

    def solve(self, maze_matrix: np.ndarray, start_point: Coord, end_point: Coord) -> SearchResult:
        began = time.perf_counter()
        self.visited = np.zeros(maze_matrix.shape, dtype=bool)
        self.stack = [(start_point, None)]
        self.parent = {}
        explored = 0
        found = False

        while self.stack:
            current, par = self.stack.pop()
            if self.visited[current]:
                continue
            self.visited[current] = True
            self.parent[current] = par
            explored += 1
            if current == end_point:
                found = True
                break
            for nb in neighbors(maze_matrix, current):
                if not self.visited[nb]:
                    self.stack.append((nb, current))

        elapsed = time.perf_counter() - began
        if not found:
            return SearchResult([], explored, elapsed, 0, False)
        path = reconstruct_path(self.parent, start_point, end_point)
        return SearchResult(path, explored, elapsed, len(path) - 1, True)
