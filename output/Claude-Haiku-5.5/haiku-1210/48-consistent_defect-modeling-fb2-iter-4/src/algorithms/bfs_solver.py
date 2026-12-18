"""Breadth-first search pathfinder that guarantees shortest paths."""

import time
from collections import deque

import numpy as np

from algorithms.common import (
    build_search_result,
    open_neighbors,
    prepare_maze,
    reconstruct_path,
    search_failure,
    validate_endpoints,
)


class BFSSolver:
    """Find the shortest path using a FIFO queue.

    Attributes:
        queue: deque of frontier nodes.
        visited_matrix: bool matrix of discovered nodes.
    """

    ALGORITHM = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visited_matrix = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start to end.

        ``nodes_explored`` counts nodes dequeued before the goal is reached.
        """
        try:
            maze = prepare_maze(maze_matrix)
            start, end = validate_endpoints(maze, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return search_failure(self.ALGORITHM, str(exc))

        began = time.perf_counter()
        self.visited_matrix = np.zeros(maze.shape, dtype=bool)
        self.visited_matrix[start] = True
        parents = {start: None}
        self.queue = deque([start])
        explored = 0
        found = False

        while self.queue:
            current = self.queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(maze, current):
                if neighbor not in parents:
                    parents[neighbor] = current
                    self.visited_matrix[neighbor] = True
                    self.queue.append(neighbor)

        elapsed = time.perf_counter() - began
        solution = reconstruct_path(parents, end) if found else []
        return build_search_result(
            self.ALGORITHM, found, solution, solution, explored, elapsed
        )
