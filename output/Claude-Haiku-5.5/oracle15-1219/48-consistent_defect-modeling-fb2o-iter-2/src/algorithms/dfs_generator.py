"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from config import DEFAULT_START_DFS
from maze_common import (
    DIRECTIONS,
    PATH_VALUE,
    WALL_VALUE,
    farthest_cell,
    normalize_coordinate,
    validate_in_bounds,
    validate_size,
)


class DFSGenerator:
    """Generates acyclic, connected mazes with an explicit DFS memory stack.

    Cell nodes sit on the lattice whose parity matches the start point
    (start % 2 on each axis), so the requested start is always a cell and is
    returned unchanged. Walls (1) between nodes are removed (set to 0) to carve
    passages.
    """

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.memory = []
        self.maze_state = None

    def generate(self, size, start_point=None):
        """Generate a maze.

        ``size`` may be (rows, columns) or a single integer for a square maze.
        Returns a dict with maze_matrix (uint8), start_point, end_point and
        generation_time. Raises ValueError/TypeError for invalid input.
        """
        if isinstance(size, (int, np.integer)) and not isinstance(size, bool):
            size = (int(size), int(size))
        height, width = validate_size(size, minimum=1)
        start = normalize_coordinate(
            DEFAULT_START_DFS if start_point is None else start_point, "start_point"
        )
        validate_in_bounds(start, (height, width), "start_point")

        began = time.perf_counter()
        maze = np.full((height, width), WALL_VALUE, dtype=np.uint8)
        state = np.zeros((height, width), dtype=np.uint8)
        self.maze_state = state

        sr, sc = start[0], start[1]
        maze[sr, sc] = PATH_VALUE
        state[sr, sc] = 1
        self.memory = [(sr, sc)]

        while self.memory:
            r, c = self.memory[-1]
            candidates = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + 2 * dr, c + 2 * dc
                if 0 <= nr < height and 0 <= nc < width and state[nr, nc] == 0:
                    candidates.append((nr, nc, dr, dc))
            if not candidates:
                self.memory.pop()
                continue
            nr, nc, dr, dc = self._rng.choice(candidates)
            maze[r + dr, c + dc] = PATH_VALUE
            maze[nr, nc] = PATH_VALUE
            state[nr, nc] = 1
            self.memory.append((nr, nc))

        end = farthest_cell(maze, (sr, sc))
        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": maze,
            "start_point": [sr, sc],
            "end_point": end,
            "generation_time": elapsed,
        }
