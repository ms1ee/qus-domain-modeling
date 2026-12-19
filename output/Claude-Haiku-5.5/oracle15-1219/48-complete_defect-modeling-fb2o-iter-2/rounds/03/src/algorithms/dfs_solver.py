"""Depth-first search path solver with explicit backtracking."""

from time import perf_counter
from typing import Any, Dict

import numpy as np

from algorithms.common import build_result, prepare_search
from maze_validator import open_neighbors


class DFSSolver:
    """Finds a path with a stack-based depth-first search.

    The stack holds the current path; when a node has no unvisited passage
    neighbour the solver backtracks by popping it. The result is a valid path
    but not necessarily the shortest one.
    """

    ALGORITHM_NAME = "dfs"

    def __init__(self) -> None:
        self.visited_matrix: np.ndarray = np.zeros((0, 0), dtype=bool)
        self.stack: list = []

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for a path from start_point to end_point."""
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_result(self.ALGORITHM_NAME, [], 0, 0.0, str(exc))

        begin = perf_counter()
        rows, cols = maze.shape
        self.visited_matrix = np.zeros((rows, cols), dtype=bool)
        self.stack = [start]
        self.visited_matrix[start] = True
        explored = 1

        while self.stack:
            current = self.stack[-1]
            if current == end:
                break
            next_node = None
            for neighbour in open_neighbors(maze, current):
                if not self.visited_matrix[neighbour]:
                    next_node = neighbour
                    break
            if next_node is None:
                self.stack.pop()  # backtrack
                continue
            self.visited_matrix[next_node] = True
            self.stack.append(next_node)
            explored += 1

        elapsed = perf_counter() - begin
        path = list(self.stack) if self.stack and self.stack[-1] == end else []
        return build_result(self.ALGORITHM_NAME, path, explored, elapsed)
