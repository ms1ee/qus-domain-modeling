"""Breadth-first pathfinding (guaranteed shortest path on unweighted grids)."""

import time
from collections import deque

import numpy as np

from algorithms.grid_utils import DIRECTIONS
from algorithms.search_result import SearchResult


def _reconstruct(parents, end):
    """Rebuild the path from start to end using the parent map."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


class BFSSolver:
    """Finds the shortest path with breadth-first search.

    Attributes:
        queue: FIFO list of frontier cells (head index moves forward).
        visited: boolean matrix of discovered cells.
    """

    def __init__(self):
        self.queue = []
        self.visited = None
        self.parents = {}

    def search(self, maze, start, end):
        """Search from start to end.

        Returns:
            SearchResult; nodes_explored counts cells dequeued (expanded).
        """
        began = time.perf_counter()
        rows, cols = maze.shape
        grid = maze.tolist()
        self.visited = np.zeros((rows, cols), dtype=bool)
        self.visited[start] = True
        self.queue = [start]
        self.parents = {start: None}
        head = 0
        explored = 0
        found = False

        while head < len(self.queue):
            cur = self.queue[head]
            head += 1
            explored += 1
            if cur == end:
                found = True
                break
            row, col = cur
            for d_row, d_col in DIRECTIONS:
                n_row, n_col = row + d_row, col + d_col
                if (
                    0 <= n_row < rows
                    and 0 <= n_col < cols
                    and grid[n_row][n_col] == 0
                    and not self.visited[n_row, n_col]
                ):
                    nxt = (n_row, n_col)
                    self.visited[nxt] = True
                    self.parents[nxt] = cur
                    self.queue.append(nxt)

        path = _reconstruct(self.parents, end) if found else []
        elapsed = time.perf_counter() - began
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
        )


def bfs_distances(maze, start):
    """Compute BFS distance from start to every open cell.

    Returns:
        int64 numpy array; unreachable cells (and walls) hold -1.
    """
    rows, cols = maze.shape
    grid = maze.tolist()
    dist = np.full((rows, cols), -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        row, col = queue.popleft()
        for d_row, d_col in DIRECTIONS:
            n_row, n_col = row + d_row, col + d_col
            if (
                0 <= n_row < rows
                and 0 <= n_col < cols
                and grid[n_row][n_col] == 0
                and dist[n_row, n_col] < 0
            ):
                dist[n_row, n_col] = dist[row, col] + 1
                queue.append((n_row, n_col))
    return dist
