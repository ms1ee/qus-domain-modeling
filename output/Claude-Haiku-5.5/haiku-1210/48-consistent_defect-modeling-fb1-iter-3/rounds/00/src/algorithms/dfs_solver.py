"""Depth-first search pathfinder."""

from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

from algorithms.common import (
    Point,
    SearchResult,
    make_result,
    open_neighbors,
    prepare_search,
    reconstruct_path,
)


class DFSSolver:
    """Find a path with an iterative depth-first search using a stack."""

    def __init__(self) -> None:
        self.stack: List[Tuple[Point, Optional[Point]]] = []

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search from start to end.

        The returned path runs from end to start along the DFS tree.
        """
        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        t0 = time.perf_counter()
        parents: Dict[Point, Optional[Point]] = {}
        self.stack = [(start, None)]
        explored = 0
        found = False

        while self.stack:
            node, parent = self.stack.pop()
            if node in parents:
                continue
            parents[node] = parent
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(maze_matrix, node):
                if neighbour not in parents:
                    self.stack.append((neighbour, node))

        elapsed = time.perf_counter() - t0
        if not found:
            return SearchResult(
                nodes_explored=explored,
                search_time=elapsed,
                error="No path exists from start to end",
            )
        path = reconstruct_path(parents, end)
        return make_result(path, explored, elapsed)
