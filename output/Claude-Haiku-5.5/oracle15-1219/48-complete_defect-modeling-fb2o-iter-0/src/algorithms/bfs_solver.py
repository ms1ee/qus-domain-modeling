"""Breadth-first pathfinding guaranteeing the shortest path."""
import time
from collections import deque

import numpy as np

from algorithms.common import SearchResult, open_neighbors, prepare_search, reconstruct_path


class BFSSolver:
    """Find the shortest path using a FIFO queue.

    Nodes are expanded in order of their distance from the start, so the
    first time the end node is dequeued the path is shortest.
    """

    algorithm_name = "bfs"

    def __init__(self):
        self.visit_status = None
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start to end.

        Args:
            maze_matrix: 2-D 0/1 maze (1 = wall, 0 = passage).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            SearchResult: shortest path, nodes explored, search time, path length, found flag.
        """
        grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()

        visited = np.zeros(grid.shape, dtype=np.uint8)
        self.visit_status = visited
        parent = {}
        self.queue = deque([start])
        visited[start] = 1
        explored = 0
        found = False

        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbor in open_neighbors(grid, node):
                if not visited[neighbor]:
                    visited[neighbor] = 1
                    parent[neighbor] = node
                    self.queue.append(neighbor)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, start, end) if found else []
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )
