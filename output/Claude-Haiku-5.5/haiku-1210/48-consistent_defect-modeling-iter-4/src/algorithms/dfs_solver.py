"""Depth-first search pathfinding with stack-based backtracking."""

from .base_solver import BaseSolver, open_neighbors, reconstruct_path


class DFSSolver(BaseSolver):
    """Finds a path using an explicit stack; the path is a simple path from start to end."""

    name = "dfs"
    space_complexity = (
        "O(V): explicit stack of pending nodes plus visited/parent maps; "
        "usually the lowest memory use")

    def _search(self, grid, start, end):
        rows = len(grid)
        cols = len(grid[0])
        visited = [[False] * cols for _ in range(rows)]
        parent = {}
        order = []
        stack = [(start, None)]
        found = False

        while stack:
            node, par = stack.pop()
            r, c = node
            if visited[r][c]:
                continue
            visited[r][c] = True
            parent[node] = par
            order.append(node)
            if node == end:
                found = True
                break
            for nb in open_neighbors(grid, node):
                if not visited[nb[0]][nb[1]]:
                    stack.append((nb, node))

        if not found:
            return None, len(order), order
        return reconstruct_path(parent, end), len(order), order
