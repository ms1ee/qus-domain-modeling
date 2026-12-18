"""Depth-first search maze solver."""

import numpy as np

from algorithms.base_solver import BaseSolver, reconstruct_path
from maze_validator import open_neighbors


class DFSSolver(BaseSolver):
    """Finds a path using a stack-based depth-first search with backtracking."""

    name = "dfs"

    def _search(self, maze, start, end):
        visited = np.zeros(maze.shape, dtype=bool)
        parent = {start: None}
        stack = [start]
        explored = 0

        while stack:
            current = stack.pop()
            if visited[current]:
                continue
            visited[current] = True
            explored += 1
            if current == end:
                return reconstruct_path(parent, end), explored
            for neighbor in open_neighbors(maze, current):
                if not visited[neighbor] and neighbor not in parent:
                    parent[neighbor] = current
                    stack.append(neighbor)

        return [], explored
