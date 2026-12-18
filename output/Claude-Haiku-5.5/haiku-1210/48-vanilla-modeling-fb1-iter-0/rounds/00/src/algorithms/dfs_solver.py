"""Depth-first-search pathfinding."""

from __future__ import annotations

import time
from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import (SearchResult, Coord, iter_neighbors, path_to_list,
                               prepare_search, reconstruct_path)


class DFSSolver:
    """Finds a path with an iterative depth-first search using an explicit stack.

    The stack holds (node, parent) pairs so that the path can be reconstructed
    by backtracking. The path found is not guaranteed to be the shortest.
    """

    def __init__(self) -> None:
        self.stack: List[Tuple[Coord, Optional[Coord]]] = []

    def solve(self, maze_matrix, start_point, end_point) -> SearchResult:
        start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return SearchResult(error=error)

        rows, cols = maze_matrix.shape
        grid = (np.asarray(maze_matrix) == 0).tolist()
        visited = set()
        parents = {}
        explored = 0
        found = False

        t0 = time.perf_counter()
        self.stack = [(start, None)]
        while self.stack:
            node, parent = self.stack.pop()
            if node in visited:
                continue
            visited.add(node)
            parents[node] = parent
            explored += 1
            if node == end:
                found = True
                break
            for n_row, n_col in iter_neighbors(node, rows, cols):
                if grid[n_row][n_col] and (n_row, n_col) not in visited:
                    self.stack.append(((n_row, n_col), node))
        elapsed = time.perf_counter() - t0

        if not found:
            return SearchResult(nodes_explored=explored, search_time=elapsed,
                                found=False, error="no path from start to end")
        path = reconstruct_path(parents, end)
        return SearchResult(path=path_to_list(path), nodes_explored=explored,
                            search_time=elapsed, path_length=len(path) - 1, found=True)
