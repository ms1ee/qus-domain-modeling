"""Prim-style randomized maze generator using a wall-status structure."""

import random
import time

import numpy as np

from config import PATH_VALUE, WALL_VALUE, PRIM_MAZE_DTYPE, DEFAULT_PRIM_START, DIRECTIONS
from algorithms._common import (
    normalize_size,
    normalize_point,
    snap_to_lattice,
    open_grid,
    farthest_cell,
)


class PrimMazeGenerator:
    """Generate perfect mazes with Prim's algorithm.

    Each lattice node stores a visit flag (in ``visited``) and the status of its
    four walls (``walls``, shape (rows, cols, 4), order: up, down, left, right;
    True = wall present). Frontier walls are kept in ``memory`` and opened in
    random order, which keeps the maze connected and acyclic.
    """

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate(self, size, start_point=None):
        """Generate a maze.

        Returns a dict with keys: maze_matrix (int32, 0 = path, 1 = wall),
        start_point, end_point, generation_time (seconds), walls, visited.
        """
        rows, cols = normalize_size(size)
        if start_point is None:
            start_point = (min(DEFAULT_PRIM_START[0], rows - 1), min(DEFAULT_PRIM_START[1], cols - 1))
        start = snap_to_lattice(normalize_point(start_point, (rows, cols), "start_point"))

        began = time.perf_counter()
        walls = np.ones((rows, cols, 4), dtype=bool)
        visited = np.zeros((rows, cols), dtype=bool)
        visited[start] = True
        memory = []  # frontier walls: (row, col, direction)

        def add_frontier(r, c):
            for d, (d_row, d_col) in enumerate(DIRECTIONS):
                n_r, n_c = r + 2 * d_row, c + 2 * d_col
                if 0 <= n_r < rows and 0 <= n_c < cols and not visited[n_r, n_c]:
                    memory.append((r, c, d))

        add_frontier(start[0], start[1])
        while memory:
            idx = self._rng.randrange(len(memory))
            memory[idx], memory[-1] = memory[-1], memory[idx]
            r, c, d = memory.pop()
            d_row, d_col = DIRECTIONS[d]
            n_r, n_c = r + 2 * d_row, c + 2 * d_col
            if visited[n_r, n_c]:
                continue
            walls[r, c, d] = False
            walls[n_r, n_c, d ^ 1] = False  # opposite direction index
            visited[n_r, n_c] = True
            add_frontier(n_r, n_c)

        maze = np.full((rows, cols), WALL_VALUE, dtype=PRIM_MAZE_DTYPE)
        for r in range(0, rows, 2):
            for c in range(0, cols, 2):
                maze[r, c] = PATH_VALUE
                for d, (d_row, d_col) in enumerate(DIRECTIONS):
                    if not walls[r, c, d]:
                        maze[r + d_row, c + d_col] = PATH_VALUE

        generation_time = time.perf_counter() - began
        end_node, _ = farthest_cell(open_grid(maze), start)
        return {
            "maze_matrix": maze,
            "start_point": [start[0], start[1]],
            "end_point": [end_node[0], end_node[1]],
            "generation_time": generation_time,
            "walls": walls,
            "visited": visited,
        }
