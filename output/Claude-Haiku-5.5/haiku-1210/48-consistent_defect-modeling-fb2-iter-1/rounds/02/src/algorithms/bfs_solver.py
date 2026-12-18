"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

import time
from collections import deque

from algorithms.common import build_path, make_result, neighbors, prepare_search


class BFSSolver:
    """Finds a shortest path using a FIFO queue."""

    algorithm_name = "bfs"

    def __init__(self):
        self.queue = deque()

    def solve(self, maze_matrix, start_point, end_point):
        """Return a dict with found_solution, path (start to end),
        explored_nodes_count, path_length and search_time."""
        open_mask, start, end = prepare_search(maze_matrix, start_point, end_point)
        t0 = time.perf_counter()
        parents = {start: None}
        self.queue = deque([start])
        explored = 0
        found = False
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(open_mask, node):
                if nb not in parents:
                    parents[nb] = node
                    self.queue.append(nb)
        elapsed = time.perf_counter() - t0
        path = build_path(parents, end) if found else []
        return make_result(found, path, explored, elapsed)
