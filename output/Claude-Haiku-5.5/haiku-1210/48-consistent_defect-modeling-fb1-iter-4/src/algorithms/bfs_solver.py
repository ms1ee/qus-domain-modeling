"""Breadth-first search pathfinder returning shortest paths."""

from __future__ import annotations

from collections import deque
from time import perf_counter
from typing import Deque, Dict, List

from algorithms.base import (
    Point,
    SearchResult,
    build_result,
    iter_open_neighbors,
    validate_search_inputs,
)


class BFSSolver:
    """Queue-based breadth-first search (shortest path on unit-cost grids)."""

    name = "bfs"

    def __init__(self) -> None:
        self.queue: Deque[Point] = deque()

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for the shortest path from start_point to end_point."""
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

        self.queue = deque([start])
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            order.append([node[0], node[1]])
            if node == end:
                found = True
                break
            for neighbour in iter_open_neighbors(passable, node):
                if neighbour not in visited:
                    visited.add(neighbour)
                    parents[neighbour] = node
                    self.queue.append(neighbour)

        return build_result(parents, start, end, explored, order, found, t0)
