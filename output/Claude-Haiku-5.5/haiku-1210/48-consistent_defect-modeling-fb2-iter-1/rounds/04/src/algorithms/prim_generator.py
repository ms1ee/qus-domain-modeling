"""Prim's algorithm based maze generation."""

import random
import time

import numpy as np

from algorithms.common import (
    cell_grid,
    cell_to_matrix,
    check_point,
    check_size,
    snap_to_cell,
)
from config import DEFAULT_PRIM_START, DIRECTIONS, PATH_VALUE, WALL_VALUE

# Index of the opposite wall direction: up<->down, left<->right.
OPPOSITE = (1, 0, 3, 2)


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


class PrimGenerator:
    """Generates perfect mazes using randomized Prim's algorithm.

    Each logical cell is stored in a vector of depth 5:
    [visited flag, up wall, down wall, left wall, right wall],
    where wall status 1 means closed and 0 means open.
    The bottom-right corner is always open and is used as the end point.
    """

    algorithm_name = "prim"

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()
        self.opened_walls = []
        self.cells = None

    @staticmethod
    def _add_walls(frontier, i, j, n, m):
        for d, (dr, dc) in enumerate(DIRECTIONS):
            if 0 <= i + dr < n and 0 <= j + dc < m:
                frontier.append((i, j, d))

    def generate(self, size, start_point=None):
        """Generate a maze.

        Returns a dict with maze_matrix (int32), start_point, end_point and
        generation_time (seconds).
        """
        if start_point is None:
            start_point = DEFAULT_PRIM_START
        rows, cols = check_size(size)
        start_r, start_c = check_point(start_point, rows, cols, "start_point")
        n, m = cell_grid(rows, cols)

        t0 = time.perf_counter()
        cells = np.zeros((n, m, 5), dtype=np.int32)
        cells[:, :, 1:] = 1
        self.cells = cells
        self.opened_walls = []

        si, sj = snap_to_cell(start_r, start_c, n, m)
        cells[si, sj, 0] = 1
        frontier = []
        self._add_walls(frontier, si, sj, n, m)

        while frontier:
            k = self.rng.randrange(len(frontier))
            frontier[k], frontier[-1] = frontier[-1], frontier[k]
            ci, cj, d = frontier.pop()
            ni, nj = ci + DIRECTIONS[d][0], cj + DIRECTIONS[d][1]
            if cells[ni, nj, 0]:
                continue
            cells[ci, cj, 1 + d] = 0
            cells[ni, nj, 1 + OPPOSITE[d]] = 0
            cells[ni, nj, 0] = 1
            self.opened_walls.append((ci, cj, d))
            self._add_walls(frontier, ni, nj, n, m)

        # Convert the wall-status structure into the standard maze matrix.
        maze = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
        maze[1:2 * n:2, 1:2 * m:2] = PATH_VALUE
        for ci, cj, d in self.opened_walls:
            dr, dc = DIRECTIONS[d]
            mr, mc = cell_to_matrix(ci, cj)
            maze[mr + dr, mc + dc] = PATH_VALUE

        base_r, base_c = cell_to_matrix(n - 1, m - 1)
        end_r, end_c = _extend_to_corner(maze, base_r, base_c)

        elapsed = time.perf_counter() - t0
        sr, sc = cell_to_matrix(si, sj)
        return {
            "maze_matrix": maze,
            "start_point": [int(sr), int(sc)],
            "end_point": [int(end_r), int(end_c)],
            "generation_time": float(elapsed),
        }
