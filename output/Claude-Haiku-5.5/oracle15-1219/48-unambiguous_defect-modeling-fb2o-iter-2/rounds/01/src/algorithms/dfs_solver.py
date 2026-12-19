"""Depth-first search pathfinder."""
from __future__ import annotations

import time
from typing import Any, List, Optional, Tuple

import numpy as np

from maze_common import Coord, neighbors, prepare_search, reconstruct_path
from models import SearchResult


class DFSSolver:
    """Stack-based DFS. Low memory; returns a valid path but not necessarily the shortest."""

    def __init__(self) -> None:
        self.visited_matrix: Optional[np.ndarray] = None
        self.stack: List[Coord] = []

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        """Search from start to end. Raises ValueError on invalid input."""
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)

        began = time.perf_counter()
        visited = np.zeros(grid.shape, dtype=bool)
        parent: dict = {}
        stack: List[Coord] = [start]
        visited[start] = True
        self.visited_matrix = visited
        self.stack = stack

        explored = 0
        found = False
        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(grid, node):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = node
                    stack.append(nb)

        elapsed = time.perf_counter() - began
        path: List[Tuple[int, int]] = reconstruct_path(parent, start, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=float(elapsed),
            path_length=len(path),
            found=found,
        )
