"""Breadth-first search pathfinding (guaranteed shortest path)."""

import time
from collections import deque
from typing import Any, Dict

from algorithms.common import iter_neighbors, prepare_search, reconstruct_path, to_coordinate_list
from config import PATH_VALUE


class BFSSolver:
    """Expand the frontier layer by layer; the first arrival is a shortest path."""

    name = "bfs"

    def solve(self, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        is_open = maze == PATH_VALUE

        began = time.perf_counter()
        parent = {start: None}
        queue = deque([start])
        explored = 0
        found = False

        while queue:
            node = queue.popleft()
            explored += 1  # node expanded
            if node == end:
                found = True
                break
            for neighbor in iter_neighbors(node, maze.shape):
                if neighbor not in parent and is_open[neighbor]:
                    parent[neighbor] = node
                    queue.append(neighbor)

        path = to_coordinate_list(reconstruct_path(parent, end)) if found else []
        elapsed = time.perf_counter() - began
        return {
            "algorithm": self.name,
            "found_solution": found,
            "path": path,
            "explored_nodes_count": explored,
            "path_length": len(path),
            "search_time": elapsed,
        }
