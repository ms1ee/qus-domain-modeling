"""Depth-first search pathfinding."""

import time

from algorithms.base import (
    build_path,
    open_neighbors,
    prepare_search,
    search_failure,
    search_success,
)


class DFSSolver:
    """Find a path with a stack-based depth-first search.

    Uses a stack for the frontier (backtracking happens implicitly when the
    stack unwinds) and a parent map to reconstruct the path. Efficient for
    finding a single path with modest memory, but the path is not guaranteed
    to be the shortest one.
    """

    ALGORITHM = "dfs"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start_point to end_point.

        Returns:
            dict with algorithm, found_solution, path ([[r, c], ...]),
            explored_nodes_count, path_length (number of nodes),
            search_time (seconds) and error (None or message).
        """
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return search_failure(self.ALGORITHM, str(exc))

        open_mask = maze == 0
        start_node = (start[0], start[1])
        end_node = (end[0], end[1])

        began = time.perf_counter()
        parent = {start_node: None}
        stack = [start_node]
        explored = 0
        found = False

        while stack:
            node = stack.pop()
            explored += 1
            if node == end_node:
                found = True
                break
            for neighbour in open_neighbors(open_mask, node[0], node[1]):
                if neighbour not in parent:
                    parent[neighbour] = node
                    stack.append(neighbour)

        elapsed = time.perf_counter() - began
        if not found:
            return search_failure(
                self.ALGORITHM,
                "no path found from start_point to end_point",
                explored,
                elapsed,
            )
        path = build_path(parent, end_node)
        return search_success(self.ALGORITHM, path, explored, elapsed)
