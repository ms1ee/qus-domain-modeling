"""Depth-first search pathfinder."""
import numpy as np

from algorithms.base_solver import BaseSolver, open_neighbors, reconstruct_path


class DFSSolver(BaseSolver):
    """Stack-based DFS. Fast and low-memory, but the path is not necessarily shortest."""

    algorithm_name = "dfs"

    def _search(self, maze, start, end):
        rows, cols = maze.shape
        visited = np.zeros((rows, cols), dtype=bool)
        parents = {start: None}
        stack = [start]
        explored = 0

        while stack:
            node = stack.pop()
            if visited[node]:
                continue
            visited[node] = True
            explored += 1
            if node == end:
                return True, reconstruct_path(parents, end), explored
            for nb in open_neighbors(maze, node):
                if not visited[nb] and nb not in parents:
                    parents[nb] = node
                    stack.append(nb)

        return False, [], explored
