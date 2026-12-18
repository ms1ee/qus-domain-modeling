"""A* path finding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time
from typing import Any, Dict, List, Tuple

from algorithms.common import build_result, neighbors_of, prepare_search

Coord = Tuple[int, int]


def heuristic(a: Coord, b: Coord) -> int:
    """Manhattan distance (admissible and consistent on unit-cost grids)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def solve(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find an optimal path with A*. explored_nodes_count counts expanded nodes."""
    grid, rows, cols, start, end = prepare_search(maze_matrix, start_point, end_point)

    began = time.perf_counter()
    counter = itertools.count()
    g_score: Dict[Coord, int] = {start: 0}
    parent: Dict[Coord, Any] = {start: None}
    closed = set()
    h0 = heuristic(start, end)
    # Heap entries: (f, h, tie-breaker, node, g). Ties prefer smaller h.
    heap = [(h0, h0, next(counter), start, 0)]
    explored = 0
    found = False

    while heap:
        f, h, _, cur, g = heapq.heappop(heap)
        if cur in closed:
            continue
        closed.add(cur)
        explored += 1
        if cur == end:
            found = True
            break
        for nb in neighbors_of(cur, grid, rows, cols):
            if nb in closed:
                continue
            ng = g + 1
            if ng < g_score.get(nb, float("inf")):
                g_score[nb] = ng
                parent[nb] = cur
                hn = heuristic(nb, end)
                heapq.heappush(heap, (ng + hn, hn, next(counter), nb, ng))
    elapsed = time.perf_counter() - began

    if not found:
        return build_result("astar", False, [], explored, 0, elapsed)
    path: List[Coord] = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return build_result("astar", True, path, explored, len(path) - 1, elapsed)
