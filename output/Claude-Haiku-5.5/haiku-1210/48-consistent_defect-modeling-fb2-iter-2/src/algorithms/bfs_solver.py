"""Breadth-first search path solver guaranteeing the shortest path."""
from __future__ import annotations

import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional

from algorithms.grid_utils import (
    Coord,
    build_search_result,
    passable_neighbors,
    prepare_matrix,
    reconstruct_path,
    validate_endpoints,
)


class BFSSolver:
    """Finds a shortest path (in steps) with breadth-first search."""

    algorithm_name = "bfs"

    def __init__(self) -> None:
        self.queue: Deque[Coord] = deque()

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        matrix = prepare_matrix(maze_matrix)
        start, end = validate_endpoints(matrix, start_point, end_point)
        began = time.perf_counter()
        self.queue = deque([start])
        parent: Dict[Coord, Optional[Coord]] = {start: None}
        expanded: List[Coord] = []
        found = False
        while self.queue:
            node = self.queue.popleft()
            expanded.append(node)
            if node == end:
                found = True
                break
            for nxt in passable_neighbors(matrix, node):
                if nxt not in parent:
                    parent[nxt] = node
                    self.queue.append(nxt)
        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return build_search_result(found, path, len(expanded), elapsed, expanded)
