"""Breadth-first search solver using a FIFO queue (guarantees shortest paths)."""

from __future__ import annotations

from collections import deque

import numpy as np

from algorithms.common import DIRECTIONS, reconstruct_path, run_search


class BFSSolver:
    """Finds the shortest path in an unweighted grid with BFS."""

    ALGORITHM = "bfs"
    SPACE_COMPLEXITY = (
        "O(V) memory: FIFO queue, parent map and visited matrix; "
        "guarantees the shortest path"
    )

    def solve(self, maze_matrix, start_point, end_point) -> dict:
        """Return a result dict (see common.build_result)."""
        return run_search(self.ALGORITHM, maze_matrix, start_point, end_point, self._search)

    def _search(self, maze: np.ndarray, start, end):
        rows, cols = maze.shape
        visited = np.zeros((rows, cols), dtype=bool)
        visited[start] = True
        parent = {start: None}
        queue = deque([start])
        order = []
        found = False
        while queue:
            node = queue.popleft()
            order.append(node)
            if node == end:
                found = True
                break
            r, c = node
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if (
                    0 <= nr < rows
                    and 0 <= nc < cols
                    and not visited[nr, nc]
                    and maze[nr, nc] == 0
                ):
                    visited[nr, nc] = True
                    parent[(nr, nc)] = node
                    queue.append((nr, nc))
        if not found:
            return False, [], order
        return True, reconstruct_path(parent, end), order
