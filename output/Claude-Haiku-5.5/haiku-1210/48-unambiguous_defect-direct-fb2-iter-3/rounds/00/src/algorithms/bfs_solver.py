"""Breadth-first search pathfinding (guaranteed shortest path in moves)."""

from collections import deque
from time import perf_counter
from typing import Any, Dict

from algorithms.grid_utils import open_neighbors
from algorithms.search_common import build_result, failure_result, prepare_search, reconstruct_path


class BFSSolver:
    """Find the shortest path using a FIFO queue."""

    algorithm_name = "bfs"

    def solve(self, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Search for the shortest path from start_point to end_point.

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            Dict with found_solution, path, explored_nodes_count,
            path_length, search_time and error.
        """
        began = perf_counter()
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return failure_result(str(exc), perf_counter() - began)

        grid = maze.tolist()
        queue = deque([start])
        parent = {start: None}
        explored = 0
        found = False
        while queue:
            node = queue.popleft()
            explored += 1
            if node == end:
                found = True
                break
            for neighbour in open_neighbors(grid, node[0], node[1]):
                if neighbour not in parent:
                    parent[neighbour] = node
                    queue.append(neighbour)

        path = reconstruct_path(parent, end) if found else []
        return build_result(found, path, explored, perf_counter() - began)
