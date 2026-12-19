"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.search_common import (
    build_search_result,
    get_open_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Queue-based breadth-first search.

    Attributes:
        queue: the BFS frontier queue.
        visited: boolean matrix of nodes dequeued (explored).
    """

    algorithm_name = "bfs"

    def __init__(self):
        self.queue = deque()
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path; returns path, explored count, time and length."""
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        self.visited = np.zeros(maze.shape, dtype=bool)
        parents = {start: None}
        self.queue = deque([start])
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            self.visited[node] = True
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in get_open_neighbors(maze, node):
                if neighbor not in parents:
                    parents[neighbor] = node
                    self.queue.append(neighbor)

        path = reconstruct_path(parents, end) if found else []
        elapsed = time.perf_counter() - began
        return build_search_result(path, explored, elapsed)
