"""Depth-first search pathfinder."""

import time

from algorithms._common import prepare_search, open_grid, neighbours, build_result


class DFSSolver:
    """Stack-based depth-first search. Backtracking happens when the stack pops
    a previously discovered node whose subtree was exhausted."""

    def solve(self, maze_matrix, start_point, end_point):
        """Search from start to end.

        Returns dict: found_solution, path (start -> end), visit_order,
        explored_nodes_count, path_length, search_time.
        """
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        grid = open_grid(maze)
        rows, cols = maze.shape

        began = time.perf_counter()
        parent = {start: None}
        stack = [start]
        visit_order = []
        found = False
        while stack:
            node = stack.pop()
            visit_order.append(node)
            if node == end:
                found = True
                break
            for nb in neighbours(node[0], node[1], rows, cols):
                if grid[nb[0]][nb[1]] and nb not in parent:
                    parent[nb] = node
                    stack.append(nb)
        elapsed = time.perf_counter() - began
        return build_result(found, parent, start, end, visit_order, elapsed)
