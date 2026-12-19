"""Breadth-first search path solver (guarantees the shortest path)."""

from collections import deque
from time import perf_counter
from typing import Any, Dict

import numpy as np

from algorithms.common import build_result, prepare_search, reconstruct_path
from maze_validator import open_neighbors


class BFSSolver:
    """Finds the shortest path in an unweighted maze using a FIFO queue."""

    ALGORITHM_NAME = "bfs"

    def __init__(self) -> None:
        self.visited_matrix: np.ndarray = np.zeros((0, 0), dtype=bool)
        self.queue: deque = deque()

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for the shortest path from start_point to end_point."""
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_result(self.ALGORITHM_NAME, [], 0, 0.0, str(exc))

        begin = perf_counter()
        rows, cols = maze.shape
        self.visited_matrix = np.zeros((rows, cols), dtype=bool)
        self.queue = deque([start])
        self.visited_matrix[start] = True
        parent = {start: None}
        explored = 0
        found = False

        while self.queue:
            current = self.queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current):
                if not self.visited_matrix[neighbour]:
                    self.visited_matrix[neighbour] = True
                    parent[neighbour] = current
                    self.queue.append(neighbour)

        elapsed = perf_counter() - begin
        path = reconstruct_path(parent, end) if found else []
        return build_result(self.ALGORITHM_NAME, path, explored, elapsed)
