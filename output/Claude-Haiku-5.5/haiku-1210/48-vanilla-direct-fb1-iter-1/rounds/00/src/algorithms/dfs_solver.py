"""Depth-first search pathfinding."""

import time

from common import make_result, neighbors, prepare_search, reconstruct_path


class DFSSolver:
    """Stack based depth-first search with parent tracking and backtracking."""

    name = "dfs"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start to end.

        Returns a dict with found_solution, path, explored_nodes_count,
        path_length, search_time and error.
        """
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return make_result(False, [], 0, 0.0, error=str(exc))

        began = time.perf_counter()
        visited = set()
        parent = {start: None}
        stack = [start]
        explored = 0
        found = False
        while stack:
            node = stack.pop()
            if node in visited:
                continue
            visited.add(node)
            explored += 1
            if node == end:
                found = True
                break
            for nb in neighbors(maze.shape, node):
                if nb not in visited and maze[nb] == 0:
                    parent[nb] = node
                    stack.append(nb)
        elapsed = time.perf_counter() - began

        path = reconstruct_path(parent, end) if found else []
        return make_result(found, path, explored, elapsed)
