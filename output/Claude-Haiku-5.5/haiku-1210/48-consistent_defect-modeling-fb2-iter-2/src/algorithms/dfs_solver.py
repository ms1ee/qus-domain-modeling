"""Depth-first search path solver using an explicit stack with backtracking."""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from algorithms.grid_utils import (
    Coord,
    build_search_result,
    passable_neighbors,
    prepare_matrix,
    reconstruct_path,
    validate_endpoints,
)


class DFSSolver:
    """Finds a path with depth-first search; the path is start -> end."""

    algorithm_name = "dfs"

    def __init__(self) -> None:
        self.stack: List[Coord] = []

    def solve(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        matrix = prepare_matrix(maze_matrix)
        start, end = validate_endpoints(matrix, start_point, end_point)
        began = time.perf_counter()
        self.stack = [start]
        parent: Dict[Coord, Optional[Coord]] = {start: None}
        expanded: List[Coord] = []
        found = False
        while self.stack:
            node = self.stack.pop()
            expanded.append(node)
            if node == end:
                found = True
                break
            for nxt in passable_neighbors(matrix, node):
                if nxt not in parent:
                    parent[nxt] = node
                    self.stack.append(nxt)
        elapsed = time.perf_counter() - began
        path = reconstruct_path(parent, end) if found else []
        return build_search_result(found, path, len(expanded), elapsed, expanded)
