"""Depth-first search pathfinder."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import (
    Coord,
    build_search_result,
    check_search_inputs,
    open_neighbors,
    reconstruct_path,
    start_timer,
)


class DFSSolver:
    """Find a path with stack-based depth-first search.

    The stack provides backtracking: when a branch is exhausted the search
    pops back to the previous node. The returned path follows the parent links
    of the DFS tree, so it is valid but not necessarily the shortest.
    """

    name = "dfs"

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for a path from ``start_point`` to ``end_point``.

        Returns:
            Dictionary with ``found_solution``, ``path`` (list of [row, col]),
            ``explored_nodes_count``, ``path_length`` and ``search_time``.

        Raises:
            ValueError, TypeError: On invalid inputs.
        """
        matrix, start, end = check_search_inputs(maze_matrix, start_point, end_point)
        began = start_timer()

        visited = np.zeros(matrix.shape, dtype=bool)
        parent: Dict[Coord, Optional[Coord]] = {start: None}
        visited[start[0], start[1]] = True
        stack = [start]
        explored = 0
        found = False

        while stack:
            node = stack.pop()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(matrix, node):
                if not visited[neighbour[0], neighbour[1]]:
                    visited[neighbour[0], neighbour[1]] = True
                    parent[neighbour] = node
                    stack.append(neighbour)

        elapsed = start_timer() - began
        path = reconstruct_path(parent, end) if found else []
        return build_search_result(found, path, explored, elapsed)
