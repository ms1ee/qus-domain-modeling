"""Breadth-first search pathfinder (shortest path on unweighted grids)."""

from __future__ import annotations

from collections import deque
from typing import Any, Deque, Dict, Optional

import numpy as np

from algorithms.common import (
    Coord,
    build_search_result,
    check_search_inputs,
    open_neighbors,
    reconstruct_path,
    start_timer,
)


class BFSSolver:
    """Find the shortest path using a FIFO queue.

    Nodes are expanded in order of their distance from the start, so the first
    time the end node is dequeued the path is guaranteed to be shortest.
    """

    name = "bfs"

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Search for the shortest path from ``start_point`` to ``end_point``.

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
        queue: Deque[Coord] = deque([start])
        explored = 0
        found = False

        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(matrix, node):
                if not visited[neighbour[0], neighbour[1]]:
                    visited[neighbour[0], neighbour[1]] = True
                    parent[neighbour] = node
                    queue.append(neighbour)

        elapsed = start_timer() - began
        path = reconstruct_path(parent, end) if found else []
        return build_search_result(found, path, explored, elapsed)
