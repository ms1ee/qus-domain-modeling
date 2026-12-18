"""A* pathfinding with a priority queue and admissible heuristics."""

import heapq
import math
import time

from algorithms.common import PathResult, open_neighbors, prepare_search, reconstruct_path

HEURISTICS = ("manhattan", "euclidean")


class AStarSolver:
    """Finds an optimal path using f = g + h with a priority queue."""

    name = "astar"

    def __init__(self, heuristic: str = "manhattan") -> None:
        if heuristic not in HEURISTICS:
            raise ValueError(f"heuristic must be one of {HEURISTICS}, got {heuristic!r}")
        self.heuristic = heuristic

    def _h(self, a, b) -> float:
        dr = abs(a[0] - b[0])
        dc = abs(a[1] - b[1])
        if self.heuristic == "manhattan":
            return float(dr + dc)
        return math.sqrt(dr * dr + dc * dc)

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        try:
            open_grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return PathResult(error=str(exc))

        began = time.perf_counter()
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        h_start = self._h(start, end)
        counter = 0
        heap = [(h_start, h_start, counter, start)]
        explored = 0
        found = False

        while heap:
            _f, _h, _tie, current = heapq.heappop(heap)
            if current in closed:
                continue
            closed.add(current)
            explored += 1
            if current == end:
                found = True
                break
            for nb in open_neighbors(open_grid, current):
                if nb in closed:
                    continue
                tentative = g_score[current] + 1
                if tentative < g_score.get(nb, math.inf):
                    g_score[nb] = tentative
                    parent[nb] = current
                    h_nb = self._h(nb, end)
                    counter += 1
                    heapq.heappush(heap, (tentative + h_nb, h_nb, counter, nb))

        elapsed = time.perf_counter() - began
        if not found:
            return PathResult(found=False, nodes_explored=explored, search_time=elapsed)

        path = reconstruct_path(parent, end)
        return PathResult(
            found=True,
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
        )
