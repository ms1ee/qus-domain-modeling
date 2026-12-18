"""Depth-first search path finding."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.base import SearchResult, neighbors, prepare_search, reconstruct_path

Node = Tuple[int, int]


class DFSSolver:
    """Finds a path with an explicit-stack depth-first search.

    Attributes:
        stack: Stack of (node, parent) entries used during the search.
        visited: Boolean visit map of the maze shape.
    """

    def __init__(self) -> None:
        self.stack: List[Tuple[Node, Optional[Node]]] = []
        self.visited: Optional[np.ndarray] = None

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> SearchResult:
        """Search for a path from start to end.

        Raises:
            ValueError: If the maze or the endpoints are invalid.
        """
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()
        self.visited = np.zeros(grid.shape, dtype=bool)
        parents: Dict[Node, Optional[Node]] = {}
        self.stack = [(start, None)]
        explored = 0
        found = False
        while self.stack:
            node, parent = self.stack.pop()
            if self.visited[node]:
                continue
            self.visited[node] = True
            parents[node] = parent
            explored += 1
            if node == end:
                found = True
                break
            for nxt in neighbors(grid, node):
                if not self.visited[nxt]:
                    self.stack.append((nxt, node))
        elapsed = time.perf_counter() - t0
        path = reconstruct_path(parents, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
            algorithm="dfs",
        )
