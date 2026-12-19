"""A* pathfinder with Manhattan distance heuristic."""

import heapq

import numpy as np

from algorithms.common import PathSolver, open_neighbors, prepare_search_inputs, reconstruct_path


class AStarSolver(PathSolver):
    """Find an optimal path using A* with a Manhattan distance heuristic."""

    name = "astar"

    def __init__(self):
        self.visited_matrix = None
        self.priority_queue = []
        self.heuristic = "manhattan"

    @staticmethod
    def manhattan(node, goal):
        """Manhattan distance heuristic (admissible on 4-connected grids)."""
        return abs(node[0] - goal[0]) + abs(node[1] - goal[1])

    def solve(self, maze_matrix, start_point, end_point):
        """Search for an optimal path from start_point to end_point."""
        try:
            maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self.failure(str(exc))

        began = self.now()
        self.visited_matrix = np.zeros(maze.shape, dtype=bool)
        g_score = {start: 0}
        parent = {start: None}
        h_start = self.manhattan(start, end)
        self.priority_queue = [(h_start, h_start, 0, start)]
        counter = 1
        explored = 0
        found = False

        while self.priority_queue:
            _, _, _, current = heapq.heappop(self.priority_queue)
            if self.visited_matrix[current]:
                continue
            self.visited_matrix[current] = True
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current):
                tentative = g_score[current] + 1
                if neighbour in g_score and tentative >= g_score[neighbour]:
                    continue
                g_score[neighbour] = tentative
                parent[neighbour] = current
                h_value = self.manhattan(neighbour, end)
                heapq.heappush(
                    self.priority_queue, (tentative + h_value, h_value, counter, neighbour)
                )
                counter += 1

        elapsed = self.now() - began
        if found:
            path = reconstruct_path(parent, end)
            return self.build_result(True, path, explored, elapsed, len(path) - 1)
        return self.build_result(False, [], explored, elapsed, 0)
