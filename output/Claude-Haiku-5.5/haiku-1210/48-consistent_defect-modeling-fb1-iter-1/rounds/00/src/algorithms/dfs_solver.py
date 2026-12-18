"""Depth-first search pathfinder using an explicit stack."""

from __future__ import annotations

from time import perf_counter
from typing import Dict, List, Optional

import numpy as np

from algorithms.grid_utils import (
    Coord,
    SearchResult,
    build_search_result,
    check_endpoints,
    normalize_point,
    open_neighbors,
    validate_maze_matrix,
)


class DFSSolver:
    """Finds a path with depth-first search and backtracking.

    ``solve`` returns a SearchResult whose ``path`` is the solution path ordered
    from end to start, and whose ``visited_order`` lists every node in the order
    it was first visited by the search.
    """

    def __init__(self, start_point, end_point) -> None:
        self.start_point: Coord = normalize_point(start_point, "start_point")
        self.end_point: Coord = normalize_point(end_point, "end_point")

    def solve(self, maze_matrix) -> SearchResult:
        maze = validate_maze_matrix(maze_matrix)
        start, end = self.start_point, self.end_point
        check_endpoints(maze, start, end)

        began = perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        parents: Dict[Coord, Optional[Coord]] = {start: None}
        visit_order: List[Coord] = [start]
        stack: List[Coord] = [start]
        visited[start[0], start[1]] = True
        found = start == end

        while stack and not found:
            node = stack[-1]
            next_node: Optional[Coord] = None
            for neighbour in open_neighbors(maze, node):
                if not visited[neighbour[0], neighbour[1]]:
                    next_node = neighbour
                    break
            if next_node is None:
                stack.pop()  # backtrack
                continue
            visited[next_node[0], next_node[1]] = True
            parents[next_node] = node
            visit_order.append(next_node)
            stack.append(next_node)
            if next_node == end:
                found = True

        elapsed = perf_counter() - began
        return build_search_result(found, parents, end, visit_order, elapsed)
