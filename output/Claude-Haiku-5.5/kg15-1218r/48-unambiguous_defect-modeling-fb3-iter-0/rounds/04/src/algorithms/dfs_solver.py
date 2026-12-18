"""Depth-first search pathfinder."""

import time

import numpy as np

from algorithms.common import (
    make_search_result,
    open_neighbors,
    reconstruct_path,
    validate_search_inputs,
)


class DFSSolver:
    """Finds a path with an explicit stack; low memory, fast for single paths.

    Attributes:
        stack: current DFS stack of coordinate tuples.
        visited: boolean matrix marking discovered cells.
    """

    def __init__(self):
        self.stack = []
        self.visited = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search from start to end.

        Returns dict with found_solution, path, nodes_explored, search_time, path_length.
        Raises ValueError for invalid inputs.
        """
        maze, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        began = time.perf_counter()
        begin_node = (start[0], start[1])
        goal = (end[0], end[1])
        self.visited = np.zeros(maze.shape, dtype=bool)
        self.visited[begin_node] = True
        parent = {begin_node: None}
        self.stack = [begin_node]
        explored = 0
        found = False

        while self.stack:
            node = self.stack.pop()
            explored += 1
            if node == goal:
                found = True
                break
            for neighbour in open_neighbors(maze, node[0], node[1]):
                if not self.visited[neighbour]:
                    self.visited[neighbour] = True
                    parent[neighbour] = node
                    self.stack.append(neighbour)

        path = reconstruct_path(parent, goal) if found else []
        return make_search_result(path, explored, time.perf_counter() - began)
