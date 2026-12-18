"""Depth-first pathfinding with an explicit stack."""

import time

import numpy as np

from algorithms.base import PathResult, PathSolver, open_neighbors, reconstruct_path


class DFSSolver(PathSolver):
    """Finds a path by depth-first search. Fast and memory-light, but not shortest."""

    algorithm_name = "dfs"

    def __init__(self):
        super().__init__()
        self.stack = []

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        maze = np.asarray(maze_matrix)
        start = self._as_tuple(start_point)
        end = self._as_tuple(end_point)

        began = time.perf_counter()
        visited = np.zeros(maze.shape, dtype=bool)
        self.visit_status = visited
        parents = {}
        self.stack = [(start, None)]
        explored = 0
        found = False

        while self.stack:
            node, parent = self.stack.pop()
            if visited[node]:
                continue
            visited[node] = True
            parents[node] = parent
            explored += 1
            if node == end:
                found = True
                break
            for nb in open_neighbors(maze, node[0], node[1]):
                if not visited[nb]:
                    self.stack.append((nb, node))

        elapsed = time.perf_counter() - began
        if not found:
            return PathResult(path=[], nodes_explored=explored, search_time=elapsed, path_length=0, found=False)
        path = reconstruct_path(parents, end)
        return PathResult(path=path, nodes_explored=explored, search_time=elapsed,
                          path_length=len(path), found=True)
