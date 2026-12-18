"""Depth-first search pathfinder with backtracking."""

from __future__ import annotations

import time
from typing import List, Optional

import numpy as np

from algorithms.base_solver import Coordinate, SearchResult, open_neighbors, validate_inputs


class DFSSolver:
    """Depth-first search that records the full walk, including backtracking steps.

    The returned path is the sequence of visited nodes in visiting order. Every
    consecutive pair of coordinates is adjacent, and the sequence starts at the
    start point and ends at the end point when a solution exists.
    """

    ALGORITHM_NAME = "DFS"

    def __init__(self) -> None:
        self.algorithm_name = self.ALGORITHM_NAME
        self.stack: List[Coordinate] = []

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for a path from start to end."""
        error, start, end = validate_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        mask = maze_matrix == 0
        visited = np.zeros(mask.shape, dtype=bool)

        began = time.perf_counter()
        visited[start] = True
        explored = 1
        self.stack = [start]
        walk: List[Coordinate] = [start]

        while self.stack and self.stack[-1] != end:
            current = self.stack[-1]
            next_node: Optional[Coordinate] = None
            for neighbor in open_neighbors(mask, current):
                if not visited[neighbor]:
                    next_node = neighbor
                    break
            if next_node is None:
                # Backtrack: dead end reached, return to the parent node.
                self.stack.pop()
                if self.stack:
                    walk.append(self.stack[-1])
            else:
                visited[next_node] = True
                explored += 1
                self.stack.append(next_node)
                walk.append(next_node)
        elapsed = time.perf_counter() - began

        found = bool(self.stack) and self.stack[-1] == end
        return SearchResult(
            path=[[r, c] for r, c in walk],
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(walk) - 1 if found else 0,
            found_solution=found,
            error=None if found else "No path found between start and end points",
        )
