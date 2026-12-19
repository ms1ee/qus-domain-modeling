"""Depth-first search pathfinding with explicit backtracking."""

import time
from typing import Any, Dict

from algorithms.common import iter_neighbors, prepare_search, to_coordinate_list
from config import PATH_VALUE


class DFSSolver:
    """Find a path using a stack; the stack always holds the current route."""

    name = "dfs"

    def solve(self, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        is_open = maze == PATH_VALUE

        began = time.perf_counter()
        visited = {start}
        visit_order = [start]
        stack = [start]
        explored = 1
        found = False

        while stack:
            node = stack[-1]
            if node == end:
                found = True
                break
            next_node = None
            for neighbor in iter_neighbors(node, maze.shape):
                if neighbor not in visited and is_open[neighbor]:
                    next_node = neighbor
                    break
            if next_node is None:
                stack.pop()  # backtrack
            else:
                visited.add(next_node)
                visit_order.append(next_node)
                stack.append(next_node)
                explored += 1

        elapsed = time.perf_counter() - began
        path = to_coordinate_list(stack) if found else []
        return {
            "algorithm": self.name,
            "found_solution": found,
            "path": path,
            "explored_nodes_count": explored,
            "path_length": len(path),
            "search_time": elapsed,
            "visited_order": to_coordinate_list(visit_order),
        }
