"""Depth-first search pathfinding with backtracking."""

import time

from algorithms.common import (
    check_maze_matrix,
    make_result,
    open_neighbors,
    validate_endpoints,
)


class DFSSolver:
    """Stack-based depth-first search.

    The returned path is the DFS walk from start to end: every forward step and every
    backtrack step is recorded, so consecutive coordinates are always adjacent (distance 1)
    and the walk begins at start_point and ends at end_point.
    """

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path.

        Returns:
            dict with found_solution, path (start -> end list of [row, col]),
            explored_nodes_count, path_length, search_time and visited_order
            (nodes in the order they were first visited).
        """
        maze = check_maze_matrix(maze_matrix)
        start, end = validate_endpoints(maze, start_point, end_point)

        began = time.perf_counter()
        stack = [start]
        visited = {start}
        visited_order = [[start[0], start[1]]]
        trail = [[start[0], start[1]]]
        found = False
        while stack:
            current = stack[-1]
            if current == end:
                found = True
                break
            next_node = None
            for neighbor in open_neighbors(maze, current):
                if neighbor not in visited:
                    next_node = neighbor
                    break
            if next_node is not None:
                visited.add(next_node)
                stack.append(next_node)
                visited_order.append([next_node[0], next_node[1]])
                trail.append([next_node[0], next_node[1]])
            else:
                stack.pop()
                if stack:
                    parent = stack[-1]
                    trail.append([parent[0], parent[1]])
        elapsed = time.perf_counter() - began

        path = trail if found else []
        return make_result(found, path, len(visited), elapsed, visited_order)
