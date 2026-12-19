"""Depth-first search pathfinding."""

from maze_common import BaseSolver, open_neighbors, reconstruct_path


class DFSSolver(BaseSolver):
    """Stack-based depth-first search with parent links for backtracking."""

    name = "dfs"

    def _search(self, grid, start, end):
        stack = [start]
        parent = {start: None}
        visited = set()
        explored = 0
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            explored += 1
            if cur == end:
                return reconstruct_path(parent, end), explored
            for nb in open_neighbors(grid, cur):
                if nb not in visited:
                    parent[nb] = cur
                    stack.append(nb)
        return [], explored
