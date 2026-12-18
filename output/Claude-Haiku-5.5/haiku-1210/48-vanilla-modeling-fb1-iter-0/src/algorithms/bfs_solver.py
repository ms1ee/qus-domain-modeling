"""Breadth-first-search pathfinding (guaranteed shortest path)."""

from __future__ import annotations

import time
from collections import deque
from typing import Deque, Optional

import numpy as np

from algorithms.common import (SearchResult, Coord, iter_neighbors, path_to_list,
                               prepare_search, reconstruct_path)


class BFSSolver:
    """Finds the shortest path (in steps) using a FIFO queue."""

    def __init__(self) -> None:
        self.queue: Deque[Coord] = deque()

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        rows, cols = maze_matrix.shape
        grid = (np.asarray(maze_matrix) == 0).tolist()
        parents = {start: None}
        explored = 0
        found = False

        t0 = time.perf_counter()
        self.queue = deque([start])
        while self.queue:
            node = self.queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for n_row, n_col in iter_neighbors(node, rows, cols):
                nb = (n_row, n_col)
                if grid[n_row][n_col] and nb not in parents:
                    parents[nb] = node
                    self.queue.append(nb)
        elapsed = time.perf_counter() - t0

        if not found:
            return SearchResult(nodes_explored=explored, search_time=elapsed,
                                found=False, error="no path from start to end")
        path = reconstruct_path(parents, end)
        return SearchResult(path=path_to_list(path), nodes_explored=explored,
                            search_time=elapsed, path_length=len(path) - 1, found=True)
