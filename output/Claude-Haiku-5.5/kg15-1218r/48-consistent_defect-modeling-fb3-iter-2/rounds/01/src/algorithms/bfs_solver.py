"""Breadth-first search solver; guarantees a shortest path."""

from collections import deque

from algorithms.grid_utils import build_result, open_neighbors, timer


class BFSSolver:
    """Queue-based breadth-first search.

    Attributes:
        queue (deque): search frontier.
        visited (dict): parent map of discovered cells.
    """

    def __init__(self):
        self.queue = deque()
        self.visited = {}

    def solve(self, maze_matrix, start_point, end_point):
        maze = maze_matrix
        start = (int(start_point[0]), int(start_point[1]))
        end = (int(end_point[0]), int(end_point[1]))
        t0 = timer()

        self.visited = {start: None}
        self.queue = deque([start])
        visit_order = [start]
        explored = 0
        found = False

        while self.queue:
            current = self.queue.popleft()
            explored += 1
            if current == end:
                found = True
                break
            for neighbour in open_neighbors(maze, current[0], current[1]):
                if neighbour not in self.visited:
                    self.visited[neighbour] = current
                    self.queue.append(neighbour)
                    visit_order.append(neighbour)

        elapsed = timer() - t0
        path = []
        if found:
            node = end
            while node is not None:
                path.append(node)
                node = self.visited[node]
        return build_result(path, explored, elapsed, visit_order)
