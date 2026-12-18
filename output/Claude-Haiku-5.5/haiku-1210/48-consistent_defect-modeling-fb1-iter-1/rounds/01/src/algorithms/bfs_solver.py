"""Breadth-first search pathfinder guaranteeing the shortest path."""

from __future__ import annotations

from collections import deque
from time import perf_counter
from typing import Dict, List, Optional

from algorithms.grid_utils import (
    Coord,
    SearchResult,
    build_search_result,
    check_endpoints,
    normalize_point,
    open_neighbors,
    validate_maze_matrix,
)


class BFSSolver:
    """Finds the shortest path using a FIFO queue.

    ``explored_nodes_count`` is the number of nodes expanded (dequeued).
    ``visited_order`` lists the expansion order.
    """

    def __init__(self, start_point, end_point) -> None:
        self.start_point: Coord = normalize_point(start_point, "start_point")
        self.end_point: Coord = normalize_point(end_point, "end_point")

    def solve(self, maze_matrix) -> SearchResult:
        maze = validate_maze_matrix(maze_matrix)
        start, end = self.start_point, self.end_point
        check_endpoints(maze, start, end)

        began = perf_counter()
        parents: Dict[Coord, Optional[Coord]] = {start: None}
        queue = deque([start])
        expanded: List[Coord] = []
        found = False

        while queue:
            node = queue.popleft()
            expanded.append(node)
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(maze, node):
                if neighbour not in parents:
                    parents[neighbour] = node
                    queue.append(neighbour)

        elapsed = perf_counter() - began
        return build_search_result(found, parents, end, expanded, elapsed)
