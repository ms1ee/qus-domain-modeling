"""Depth-first (recursive backtracker) maze generation."""

import random
import time

import numpy as np

from config import DEFAULT_START_DFS
from maze_common import (
    DIRECTIONS,
    PATH_VALUE,
    farthest_cell,
    node_count,
    normalize_coordinate,
    snap_to_node,
    validate_in_bounds,
    validate_size,
)


class DFSGenerator:
    """Generates acyclic, connected mazes with an explicit DFS memory stack.

    Cell nodes sit at even row/column indices. Walls (0) occupy every other
    position and are removed (set to 1) to carve passages between adjacent nodes.
    """

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.memory = []
        self.maze_state = None

    def generate(self, size, start_point=None):
        """Generate a maze.

        Returns a dict with maze_matrix (uint8), start_point, end_point and
        generation_time. Raises ValueError/TypeError for invalid input.
        """
        height, width = validate_size(size, minimum=1)
        start = normalize_coordinate(
            DEFAULT_START_DFS if start_point is None else start_point, "start_point"
        )
        validate_in_bounds(start, (height, width), "start_point")

        began = time.perf_counter()
        maze = np.zeros((height, width), dtype=np.uint8)
        state = np.zeros((height, width), dtype=np.uint8)
        self.maze_state = state

        rows = node_count(height, 0)
        cols = node_count(width, 0)
        sr = snap_to_node(start[0], rows, 0)
        sc = snap_to_node(start[1], cols, 0)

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
