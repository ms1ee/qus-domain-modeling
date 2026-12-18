"""Breadth-first search pathfinder guaranteeing shortest paths."""

import time
from collections import deque

import numpy as np

from maze_utils import (build_search_result, open_neighbors,
                        prepare_search_inputs, reconstruct_path)


class BFSSolver:
    """Finds the shortest path (in steps) with breadth-first search."""

    ALGORITHM_NAME = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a shortest path. Returns the standard search result dictionary."""
        maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        self.visited = np.zeros(maze.shape, dtype=bool)
        parent = {}
        self.queue = deque([start])
        self.visited[start] = True
        explored = 0
        found = False

        while self.queue:
            current = self.queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for neighbor in open_neighbors(maze, current[0], current[1]):
                if not self.visited[neighbor]:
                    self.visited[neighbor] = True
                    parent[neighbor] = current
                    self.queue.append(neighbor)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return build_search_result(found, path, explored, elapsed)
