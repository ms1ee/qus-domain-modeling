"""Breadth-first search pathfinder guaranteeing shortest paths."""
import time
from collections import deque

import numpy as np

from algorithms.grid_utils import (
    build_search_result,
    iter_neighbors,
    prepare_search,
    reconstruct_path,
)


class BFSSolver:
    """Finds the shortest path (fewest steps) with breadth-first search.

    Attributes:
        queue: the FIFO frontier (collections.deque).
        visited_matrix: boolean matrix of discovered nodes.
    """

    def __init__(self):
        self.queue = deque()
        self.visited_matrix = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for the shortest path from start_point to end_point.

        Returns:
            dict with found_solution, path (start to end), explored_nodes_count
            (nodes expanded), path_length, search_time and visit_order.
        """
        passable, start, end = prepare_search(maze_matrix, start_point, end_point)
        began = time.perf_counter()
        shape = passable.shape
        visited = np.zeros(shape, dtype=bool)
        self.visited_matrix = visited

        parent = {start: None}
        visited[start] = True
        self.queue = deque([start])
        visit_order = []
        explored = 0
        found = False

        while self.queue:
            current = self.queue.popleft()
            explored += 1
            visit_order.append(current)
            if current == end:
                found = True
                break
            for nxt in iter_neighbors(current, shape):
                if bool(passable[nxt]) and not visited[nxt]:
                    visited[nxt] = True
                    parent[nxt] = current
                    self.queue.append(nxt)

        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return build_search_result(found, path, explored, elapsed, visit_order)
