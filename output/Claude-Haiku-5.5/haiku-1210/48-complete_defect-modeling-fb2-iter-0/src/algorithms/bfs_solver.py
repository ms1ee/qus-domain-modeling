"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

from __future__ import annotations

import time
from collections import deque
from typing import Deque, Dict

import numpy as np

from algorithms.common import (
    OPEN,
    Coord,
    PathResult,
    iter_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Finds the shortest path using a FIFO queue.

    Attributes:
        queue: the BFS frontier queue.
        visited_matrix: boolean matrix of discovered cells.
    """

    def __init__(self) -> None:
        self.queue: Deque[Coord] = deque()
        self.visited_matrix = None

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        """Search for the shortest path. Raises ValueError for invalid inputs."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        shape = maze.shape

        started = time.perf_counter()
        visited = np.zeros(shape, dtype=bool)
        parents: Dict[Coord, Coord] = {}
        self.queue = deque([start])
        visited[start] = True
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in iter_neighbors(shape, node):
                if maze[neighbor] == OPEN and not visited[neighbor]:
                    visited[neighbor] = True
                    parents[neighbor] = node
                    self.queue.append(neighbor)

        elapsed = time.perf_counter() - started
        self.visited_matrix = visited
        if not found:
            return PathResult([], explored, elapsed, 0, False)
        path = reconstruct_path(parents, start, end)
        return PathResult(path, explored, elapsed, len(path), True)
