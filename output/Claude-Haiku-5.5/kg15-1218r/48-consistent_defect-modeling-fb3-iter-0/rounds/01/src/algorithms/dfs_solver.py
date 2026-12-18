"""Depth-first search pathfinding with explicit backtracking."""

import time

import numpy as np

from algorithms.common import build_search_result, check_search_inputs, open_neighbors


class DFSSolver:
    """Finds a path using an explicit stack; the stack holds the current route.

    The result path is the continuous route on the stack when the end is
    reached, ordered from start to end (the natural DFS direction). Backtracking
    is implicit. visit_order lists every node visited in visiting order.
    """

    algorithm_name = "dfs"

    def __init__(self):
        self.stack = []
        self.visit_status = None

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point.

        Returns:
            dict with found_solution, path (start -> end), path_length,
            explored_nodes_count, search_time, visit_order, error.
        """
        try:
            maze, start, end = check_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return build_search_result(False, [], 0, 0.0, [], error=str(exc))

        rows, cols = maze.shape
        grid = maze.tolist()
        visited = np.zeros((rows, cols), dtype=bool)
        self.visit_status = visited
        visit_order = []

        began = time.perf_counter()
        visited[start[0], start[1]] = True
        visit_order.append([start[0], start[1]])
        explored = 1
        self.stack = [start]
        frames = [(start, open_neighbors(grid, start[0], start[1]))]
        found = start == end

        while frames and not found:
            _, neighbours = frames[-1]
            nxt = next(neighbours, None)
            if nxt is None:
                frames.pop()
                self.stack.pop()
                continue
            if visited[nxt[0], nxt[1]]:
                continue
            visited[nxt[0], nxt[1]] = True
            explored += 1
            visit_order.append([nxt[0], nxt[1]])
            frames.append((nxt, open_neighbors(grid, nxt[0], nxt[1])))
            self.stack.append(nxt)
            if nxt == end:
                found = True

        elapsed = time.perf_counter() - began
        path = [[node[0], node[1]] for node in self.stack] if found else []
        return build_search_result(found, path, explored, elapsed, visit_order)
