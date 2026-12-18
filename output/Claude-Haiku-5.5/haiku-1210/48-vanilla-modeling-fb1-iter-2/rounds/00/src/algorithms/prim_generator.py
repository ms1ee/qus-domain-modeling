"""Randomised Prim maze generation using a per-cell status vector."""

import random

import numpy as np

# Per-cell status vector layout (depth 5):
# [visited, wall_up, wall_down, wall_left, wall_right]; 1 = wall, 0 = open.
VISITED = 0
WALL_UP, WALL_DOWN, WALL_LEFT, WALL_RIGHT = 1, 2, 3, 4

# name -> (row step, col step, own wall index, opposite wall index)
DIRECTIONS = {
    "up": (-1, 0, WALL_UP, WALL_DOWN),
    "down": (1, 0, WALL_DOWN, WALL_UP),
    "left": (0, -1, WALL_LEFT, WALL_RIGHT),
    "right": (0, 1, WALL_RIGHT, WALL_LEFT),
}


class PrimMazeGenerator:
    """Generates a perfect maze with Prim's algorithm over wall records."""

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.memory = []
        self.wall_status_vector = []
        self.cell_rows = 0
        self.cell_cols = 0

    def generate(self, rows, cols, start_point):
        """Return a uint8 maze matrix of shape (rows, cols).

        start_point must be a valid cell position (even row and column).
        """
        self.cell_rows = (rows + 1) // 2
        self.cell_cols = (cols + 1) // 2
        sr, sc = start_point[0] // 2, start_point[1] // 2
        self.wall_status_vector = [
            [[0, 1, 1, 1, 1] for _ in range(self.cell_cols)] for _ in range(self.cell_rows)
        ]
        self.wall_status_vector[sr][sc][VISITED] = 1
        self.memory = []
        self._record_walls(sr, sc)

        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            r, c, direction = self.memory.pop()
            dr, dc, own, opposite = DIRECTIONS[direction]
            nr, nc = r + dr, c + dc
            if self.wall_status_vector[nr][nc][VISITED]:
                continue
            self.wall_status_vector[r][c][own] = 0
            self.wall_status_vector[nr][nc][opposite] = 0
            self.wall_status_vector[nr][nc][VISITED] = 1
            self._record_walls(nr, nc)
        return self._to_maze(rows, cols)

    def _record_walls(self, r, c):
        """Add the walls of cell (r, c) that lead to in-bounds cells to memory."""
        for name, (dr, dc, _, _) in DIRECTIONS.items():
            nr, nc = r + dr, c + dc
            if 0 <= nr < self.cell_rows and 0 <= nc < self.cell_cols:
                self.memory.append((r, c, name))

    def _to_maze(self, rows, cols):
        """Convert the wall status matrix into the standard 0/1 maze format."""
        maze = np.ones((rows, cols), dtype=np.uint8)
        for r in range(self.cell_rows):
            for c in range(self.cell_cols):
                status = self.wall_status_vector[r][c]
                maze[2 * r, 2 * c] = 0
                if status[WALL_RIGHT] == 0 and c + 1 < self.cell_cols:
                    maze[2 * r, 2 * c + 1] = 0
                if status[WALL_DOWN] == 0 and r + 1 < self.cell_rows:
                    maze[2 * r + 1, 2 * c] = 0
        return maze
