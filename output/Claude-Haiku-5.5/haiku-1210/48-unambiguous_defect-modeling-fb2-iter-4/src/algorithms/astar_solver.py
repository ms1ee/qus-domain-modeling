"""A* pathfinder with a Manhattan-distance heuristic."""
from __future__ import annotations

import heapq
import itertools
import time

from common import PathResult, Point, Solver, open_neighbors, prepare_search, reconstruct_path


def manhattan_distance(a: Point, b: Point) -> int:
    """Manhattan distance between two grid coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class AStarSolver(Solver):
    """A* search. With unit step costs and the consistent Manhattan
    heuristic it returns an optimal (shortest) path while typically
    expanding far fewer nodes than BFS.
    """

    name = "astar"

    def __init__(self):
        self.priority_queue = []
        self.heuristic = "manhattan"

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        t_start = time.perf_counter()

        open_heap = []
        self.priority_queue = open_heap
        counter = itertools.count()
        g_score = {start: 0}
        parent = {start: None}
        closed = set()

        h_start = manhattan_distance(start, end)
        heapq.heappush(open_heap, (h_start, h_start, next(counter), start))

        explored = 0
        found = False
        while open_heap:
            _, _, _, node = heapq.heappop(open_heap)
            if node in closed:
                continue
            closed.add(node)
            explored += 1
            if node == end:
                found = True
                break
            g_node = g_score[node]
            for nb in open_neighbors(maze, node):
                if nb in closed:
                    continue
                tentative_g = g_node + 1
                if tentative_g < g_score.get(nb, float("inf")):
                    g_score[nb] = tentative_g
                    parent[nb] = node
                    h_nb = manhattan_distance(nb, end)
                    heapq.heappush(open_heap, (tentative_g + h_nb, h_nb, next(counter), nb))

        elapsed = time.perf_counter() - t_start
        path = reconstruct_path(parent, end) if found else []
        return PathResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
        )
