"""Depth-first search pathfinder with backtracking trace."""

from __future__ import annotations

import time
from typing import List

from algorithms.common import (
    Point,
    SearchResult,
    make_result,
    open_neighbors,
    prepare_search,
)


class DFSSolver:
    """Find a path with an iterative depth-first search using a stack.

    The returned path is the full visiting trace, including backtracking
    steps, so consecutive coordinates are always adjacent. It is ordered
    from end to start, consistent with the other solvers.
    """

    def __init__(self) -> None:
        self.stack: List[Point] = []

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search from start to end; the returned path runs from end to start."""
        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        t0 = time.perf_counter()
        visited = {start}
        explored = 1
        route: List[Point] = [start]
        trace: List[Point] = [start]
        self.stack = route
        found = False

        while route:
            node = route[-1]
            if node == end:
                found = True
                break
            next_node = None
            for neighbour in open_neighbors(maze_matrix, node):
                if neighbour not in visited:
                    next_node = neighbour
                    break
            if next_node is None:
                route.pop()
                if route:
                    trace.append(route[-1])
            else:
                visited.add(next_node)
                explored += 1
                route.append(next_node)
                trace.append(next_node)

        elapsed = time.perf_counter() - t0
        if not found:
            return SearchResult(
                nodes_explored=explored,
                search_time=elapsed,
                error="No path exists from start to end",
            )
        path = [[row, col] for row, col in reversed(trace)]
        return make_result(path, explored, elapsed)
