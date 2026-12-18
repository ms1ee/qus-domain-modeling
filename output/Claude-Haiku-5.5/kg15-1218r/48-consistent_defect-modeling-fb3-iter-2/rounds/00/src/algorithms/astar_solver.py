"""A* search solver with Manhattan or Euclidean heuristics."""

import heapq
import math

from algorithms.grid_utils import build_result, open_neighbors, timer

HEURISTICS = ("manhattan", "euclidean")


class AStarSolver:
    """Optimal heuristic search.

    With unit step costs both supported heuristics are consistent, so the
    first path returned to the goal is a shortest path, identical in length
    to BFS.

    Attributes:
        priority_queue (list): binary heap of (f, g, counter, node).
        heuristic (str): name of the heuristic in use.
    """

    def __init__(self, heuristic="manhattan"):
        if heuristic not in HEURISTICS:
            raise ValueError(
                f"unsupported heuristic '{heuristic}'; choose from {HEURISTICS}"
            )
        self.heuristic = heuristic
        self.priority_queue = []

    def _h(self, node, goal):
        d_row = node[0] - goal[0]
        d_col = node[1] - goal[1]
        if self.heuristic == "euclidean":
            return math.hypot(d_row, d_col)
        return abs(d_row) + abs(d_col)

    def solve(self, maze_matrix, start_point, end_point):
        maze = maze_matrix
        start = (int(start_point[0]), int(start_point[1]))
        end = (int(end_point[0]), int(end_point[1]))
        t0 = timer()

        counter = 0
        self.priority_queue = [(self._h(start, end), 0, counter, start)]
        g_score = {start: 0}
        parent = {start: None}
        closed = set()
        visit_order = []
        explored = 0
        found = False

        while self.priority_queue:
            _, g_cur, _, current = heapq.heappop(self.priority_queue)
            if current in closed:
                continue
            closed.add(current)
            explored += 1
            visit_order.append(current)
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current[0], current[1]):
                new_g = g_cur + 1
                if neighbour not in g_score or new_g < g_score[neighbour]:
                    g_score[neighbour] = new_g
                    parent[neighbour] = current
                    counter += 1
                    heapq.heappush(
                        self.priority_queue,
                        (new_g + self._h(neighbour, end), new_g, counter, neighbour),
                    )

        elapsed = timer() - t0
        path = []
        if found:
            node = end
            while node is not None:
                path.append(node)
                node = parent[node]
        return build_result(path, explored, elapsed, visit_order)
