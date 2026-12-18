"""Breadth-first search pathfinding guaranteeing the shortest path."""

from collections import deque

from .base_solver import BaseSolver, open_neighbors, reconstruct_path


class BFSSolver(BaseSolver):
    """Finds a shortest path (in steps) using a FIFO queue."""

    name = "bfs"
    space_complexity = (
        "O(V): FIFO queue plus visited/parent maps; memory grows with the search frontier")

    def _search(self, grid, start, end):
        parent = {start: None}
        queue = deque([start])
        order = []
        found = False

        while queue:
            node = queue.popleft()
            order.append(node)
            if node == end:
                found = True
                break
            for nb in open_neighbors(grid, node):
                if nb not in parent:
                    parent[nb] = node
                    queue.append(nb)

        if not found:
            return None, len(order), order
        return reconstruct_path(parent, end), len(order), order
