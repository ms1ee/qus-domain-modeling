"""Breadth-first search pathfinder (shortest path on unweighted grids)."""
from __future__ import annotations

import time
from collections import deque

import numpy as np

from common import PathResult, Solver, open_neighbors, prepare_search, reconstruct_path


class BFSSolver(Solver):
    """Queue-based breadth-first search that guarantees the shortest path."""

    name = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        t_start = time.perf_counter()

        visited = np.zeros(maze.shape, dtype=bool)
        self.visited = visited
        parent = {start: None}
        queue = deque([start])
        self.queue = queue
        visited[start] = True

        explored = 0
        found = False
        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze, node):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = node
                    queue.append(nb)

        elapsed = time.perf_counter() - t_start
        path = reconstruct_path(parent, end) if found else []
        return PathResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
        )
