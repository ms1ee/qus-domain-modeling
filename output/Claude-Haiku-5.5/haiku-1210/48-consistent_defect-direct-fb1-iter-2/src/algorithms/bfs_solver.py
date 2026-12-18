"""Breadth-first search path finding (shortest path on unweighted grids)."""

import time
from collections import deque
from typing import Any, Dict, List, Tuple

from algorithms.common import build_result, neighbors_of, prepare_search

Coord = Tuple[int, int]


def _reconstruct(parent: Dict[Coord, Any], end: Coord) -> List[Coord]:
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a shortest path with BFS. explored_nodes_count counts dequeued nodes."""
    grid, rows, cols, start, end = prepare_search(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    parent: Dict[Coord, Any] = {start: None}
    queue = deque([start])
    explored = 0
    found = False
    while queue:
        cur = queue.popleft()
        explored += 1
        if cur == end:
            found = True
            break
        for nb in neighbors_of(cur, grid, rows, cols):
            if nb not in parent:
                parent[nb] = cur
                queue.append(nb)
    elapsed = time.perf_counter() - began

    if not found:
        return build_result("bfs", False, [], explored, 0, elapsed)
    path = _reconstruct(parent, end)
    return build_result("bfs", True, path, explored, len(path) - 1, elapsed)
