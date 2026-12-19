"""Breadth-first search pathfinder guaranteeing shortest paths."""

from collections import deque

import numpy as np

from algorithms.common import PathSolver, open_neighbors, prepare_search_inputs, reconstruct_path


class BFSSolver(PathSolver):
    """Find the shortest path with queue-based breadth-first search."""

    name = "bfs"

    def __init__(self):
        self.visited_matrix = None
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start_point to end_point."""
        try:
            maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self.failure(str(exc))

        began = self.now()
        self.visited_matrix = np.zeros(maze.shape, dtype=bool)
        self.visited_matrix[start] = True
        self.queue = deque([start])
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

        elapsed = self.now() - began
        if found:
            path = reconstruct_path(parent, end)
            return self.build_result(True, path, explored, elapsed, len(path) - 1)
        return self.build_result(False, [], explored, elapsed, 0)
