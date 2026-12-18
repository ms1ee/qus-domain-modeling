"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.common import PathResult, neighbors_of, reconstruct_path


class BFSSolver:
    """Finds a shortest path using a FIFO queue."""

    def __init__(self):
        self.visit_status = None
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start_point to end_point.

        Returns a PathResult.
        """
        maze = np.asarray(maze_matrix)
        start = (int(start_point[0]), int(start_point[1]))
        end = (int(end_point[0]), int(end_point[1]))

        started = time.perf_counter()
        self.visit_status = np.zeros(maze.shape, dtype=bool)
        self.queue = deque([start])
        self.visit_status[start] = True
        parent = {start: None}
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in neighbors_of(maze, node):
                if not self.visit_status[neighbor]:
                    self.visit_status[neighbor] = True
                    parent[neighbor] = node
                    self.queue.append(neighbor)

        elapsed = time.perf_counter() - started
        path = reconstruct_path(parent, start, end) if found else []
        return PathResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
