"""Depth-first search path solver using an explicit stack."""

from .base_solver import BaseSolver
from .common import open_neighbors, reconstruct_path


class DFSSolver(BaseSolver):
    """Finds a path by depth-first search. Low memory, not guaranteed shortest."""

    algorithm_name = "dfs"

    def __init__(self):
        self.stack = []

    def _search(self, grid, start, end):
        parents = {start: None}
        self.stack = [start]
        explored = 0
        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == end:
                return reconstruct_path(parents, end), explored
            for neighbour in open_neighbors(grid, node):
                if neighbour not in parents:
                    parents[neighbour] = node
                    self.stack.append(neighbour)
        return None, explored
