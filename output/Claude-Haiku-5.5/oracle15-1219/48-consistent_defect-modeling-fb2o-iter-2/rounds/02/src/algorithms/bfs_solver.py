"""Breadth-first search pathfinding (shortest path on unweighted grids)."""

from collections import deque

from maze_common import BaseSolver, open_neighbors, reconstruct_path


class BFSSolver(BaseSolver):
    """Queue-based breadth-first search that guarantees the shortest path."""

    name = "bfs"

    def _search(self, grid, start, end):
        queue = deque([start])
        parent = {start: None}
        explored = 0
        while queue:
            cur = queue.popleft()
            explored += 1
            if cur == end:
                return reconstruct_path(parent, end), explored
            for nb in open_neighbors(grid, cur):
                if nb not in parent:
                    parent[nb] = cur
                    queue.append(nb)
        return [], explored
