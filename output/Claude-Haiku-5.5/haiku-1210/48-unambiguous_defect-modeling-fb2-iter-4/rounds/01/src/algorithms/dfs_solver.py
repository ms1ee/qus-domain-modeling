"""Depth-first search pathfinder."""
from __future__ import annotations

import time

import numpy as np

from common import PathResult, Solver, open_neighbors, prepare_search, reconstruct_path


class DFSSolver(Solver):
    """Stack-based depth-first search.

    Uses low memory and returns the first path discovered, which is not
    necessarily the shortest one.
    """

    name = "dfs"

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        t_start = time.perf_counter()

        visited = np.zeros(maze.shape, dtype=bool)
        self.visited = visited
        parent = {start: None}
        stack = [start]
        self.stack = stack
        visited[start] = True

        explored = 0
        found = False
        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze, node):
                if not visited[nb]:
                    visited[nb] = True
                    parent[nb] = node
                    stack.append(nb)

        elapsed = time.perf_counter() - t_start
        path = reconstruct_path(parent, end) if found else []
        return PathResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
        )
