"""Breadth-first search pathfinder guaranteeing the shortest path."""

from __future__ import annotations

import time
from collections import deque

from algorithms.common import (
    SearchResult,
    open_neighbors,
    path_length_of,
    prepare_search_inputs,
    reconstruct_path,
)


class BFSSolver:
    """Find the shortest path using a FIFO queue.

    Attributes:
        queue: the deque used during the most recent search.
    """

    algorithm_name = "bfs"

    def __init__(self):
        self.queue: deque = deque()

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        """Search for a shortest path from start_point to end_point.

        Raises:
            ValueError / TypeError for invalid maze or points.
        """
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        rows, cols = maze.shape
        visited = [[False] * cols for _ in range(rows)]
        parent = {}
        self.queue = deque([start])
        visited[start[0]][start[1]] = True
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze, node):
                if not visited[nb[0]][nb[1]]:
                    visited[nb[0]][nb[1]] = True
                    parent[nb] = node
                    self.queue.append(nb)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return SearchResult(
            found=found,
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=path_length_of(path),
        )
