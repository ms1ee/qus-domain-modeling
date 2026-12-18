"""Depth-first search solver using an explicit stack."""

from __future__ import annotations

import numpy as np

from algorithms.common import DIRECTIONS, reconstruct_path, run_search


class DFSSolver:
    """Finds a path with depth-first search (stack-based, with backtracking)."""

    ALGORITHM = "dfs"
    SPACE_COMPLEXITY = (
        "O(V) memory: explicit stack plus visited matrix; "
        "low memory use but the path found is not guaranteed to be shortest"
    )

    def solve(self, maze_matrix, start_point, end_point) -> dict:
        """Return a result dict (see common.build_result)."""
        return run_search(self.ALGORITHM, maze_matrix, start_point, end_point, self._search)

    def _search(self, maze: np.ndarray, start, end):
        rows, cols = maze.shape
        visited = np.zeros((rows, cols), dtype=bool)
        parent = {}
        stack = [start]
        visited[start] = True
        order = []
        found = False
        while stack:
            node = stack.pop()  # popping an exhausted node is the backtrack step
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
                    stack.append((nr, nc))
        if not found:
            return False, [], order
        return True, reconstruct_path(parent, end), order
