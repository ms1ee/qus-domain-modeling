"""A* pathfinding with a Manhattan-distance heuristic."""

import heapq
import itertools
import time

import numpy as np

from utils.grid import check_search_inputs, neighbors, open_list, reconstruct_path


def manhattan_distance(node, end):
    """Admissible and consistent heuristic for 4-connected grids."""
    return abs(node[0] - end[0]) + abs(node[1] - end[1])


class AStarSolver:
    """Finds an optimal path using f = g + h with a binary heap."""

    algorithm_name = "astar"

    def __init__(self):
        self.heuristic = "manhattan"
        self.priority_queue = []
        self.visited_matrix = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path. Returns a dict with path and statistics."""
        start, end = check_search_inputs(maze_matrix, start_point, end_point)
        began = time.perf_counter()
        open_grid = open_list(maze_matrix)
        counter = itertools.count()

        g_score = {start: 0}
        parent = {start: None}
        closed = np.zeros(maze_matrix.shape, dtype=bool)
        h_start = manhattan_distance(start, end)
        self.priority_queue = [(h_start, h_start, next(counter), start)]
        explored = 0
        found = False

        while self.priority_queue:
            _, h_value, _, node = heapq.heappop(self.priority_queue)
            if closed[node]:
                continue
            closed[node] = True
            explored += 1
            if node == end:
                found = True
                break
            g_node = g_score[node]
            for nb in neighbors(open_grid, node[0], node[1]):
                if closed[nb]:
                    continue
                tentative = g_node + 1
                if nb not in g_score or tentative < g_score[nb]:
                    g_score[nb] = tentative
                    parent[nb] = node
                    h_nb = manhattan_distance(nb, end)
                    heapq.heappush(
                        self.priority_queue,
                        (tentative + h_nb, h_nb, next(counter), nb),
                    )

        self.visited_matrix = closed
        path = reconstruct_path(parent, end) if found else []
        elapsed = time.perf_counter() - began
        return {
            "found_solution": found,
            "path": path,
            "explored_nodes_count": explored,
            "search_time": elapsed,
            "path_length": len(path),
            "algorithm": self.algorithm_name,
        }
