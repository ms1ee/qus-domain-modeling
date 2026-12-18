"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from algorithms.common import check_point, check_size
from config import DEFAULT_DFS_START, DIRECTIONS, PATH_VALUE, WALL_VALUE


def _extend_to_corner(maze, r, c):
    """Open a straight tail from (r, c) to the bottom-right corner.

    The tail only touches the cell at (r, c), so the maze stays a tree.
    Returns the corner coordinates.
    """
    rows, cols = maze.shape
    while r < rows - 1:
        r += 1
        maze[r, c] = PATH_VALUE
    while c < cols - 1:
        c += 1
        maze[r, c] = PATH_VALUE
    return r, c


class DFSGenerator:
    """Generates acyclic, connected mazes using randomized DFS.

    Logical cells sit at even matrix coordinates (0, 2, 4, ...), so the
    top-left corner [0, 0] is a valid open cell. Passages between cells are
    carved through the odd positions in between. The bottom-right corner is
    always open and is used as the end point.
    """

    algorithm_name = "dfs"

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.memory = []
        self.maze_state = None

    def generate(self, size, start_point=None):
        """Generate a maze.

        Returns a dict with maze_matrix (uint8), start_point, end_point and
        generation_time (seconds).
        """
        if start_point is None:
            start_point = DEFAULT_DFS_START
        rows, cols = check_size(size)
        start_r, start_c = check_point(start_point, rows, cols, "start_point")

        # Number of cells along each axis: positions 0, 2, 4, ... below rows/cols.
        n = (rows + 1) // 2
        m = (cols + 1) // 2

        t0 = time.perf_counter()
        maze = np.full((rows, cols), WALL_VALUE, dtype=np.uint8)
        maze[::2, ::2] = PATH_VALUE
        state = np.zeros((rows, cols), dtype=np.uint8)

        si = min(start_r // 2, n - 1)
        sj = min(start_c // 2, m - 1)
        sr, sc = 2 * si, 2 * sj
        state[sr, sc] = 1
        self.memory = [(sr, sc)]
        self.maze_state = state

        max_r = 2 * (n - 1)
        max_c = 2 * (m - 1)
        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + 2 * dr, c + 2 * dc
                if 0 <= nr <= max_r and 0 <= nc <= max_c and state[nr, nc] == 0:
                    options.append((nr, nc, dr, dc))
            if not options:
                self.memory.pop()
                continue
            nr, nc, dr, dc = self.rng.choice(options)
            maze[r + dr, c + dc] = PATH_VALUE
            state[nr, nc] = 1
            self.memory.append((nr, nc))

        end_r, end_c = _extend_to_corner(maze, max_r, max_c)

        elapsed = time.perf_counter() - t0
        return {
            "maze_matrix": maze,
            "start_point": [int(sr), int(sc)],
            "end_point": [int(end_r), int(end_c)],
            "generation_time": float(elapsed),
        }
