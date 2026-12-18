"""Depth-first search pathfinder using an explicit stack."""

from __future__ import annotations

from typing import Dict, List, Tuple

from algorithms.base import (
    Point,
    SearchResult,
    build_result,
    iter_open_neighbors,
    validate_search_inputs,
)
from time import perf_counter


class DFSSolver:
    """Stack-based depth-first search."""

    name = "dfs"

    def __init__(self) -> None:
        self.stack: List[Point] = []

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for a path from start_point to end_point."""
        arr, start, end, err = validate_search_inputs(maze_matrix, start_point, end_point)
        if err:
            return SearchResult(error=err)

        t0 = perf_counter()
        passable = (arr == 0).tolist()
        visited = {start}
        parents: Dict[Point, Point] = {}
        order: List[List[int]] = []
        explored = 0
        found = False

        self.stack = [start]
        while self.stack:
            node = self.stack.pop()
            explored += 1
            order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            for neighbour in iter_open_neighbors(passable, node):
                if neighbour not in visited:
                    visited.add(neighbour)
                    parents[neighbour] = node
                    self.stack.append(neighbour)

        return build_result(parents, start, end, explored, order, found, t0)


__all__: Tuple[str, ...] = ("DFSSolver",)
