"""Prim-style randomized maze generation on a wall-status grid."""

import random
import time
from dataclasses import dataclass

import numpy as np

from config import DEFAULT_START_PRIM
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

_WALL_ATTR = {
    (-1, 0): "wall_top",
    (1, 0): "wall_bottom",
    (0, -1): "wall_left",
    (0, 1): "wall_right",
}
_OPPOSITE = {
    (-1, 0): (1, 0),
    (1, 0): (-1, 0),
    (0, -1): (0, 1),
    (0, 1): (0, -1),
}


@dataclass
class Cell:
    """A maze cell with a visit flag and the status of its four walls."""

    row: int
    column: int
    visited: bool = False
    wall_top: bool = True
    wall_bottom: bool = True
    wall_left: bool = True
    wall_right: bool = True


class PrimGenerator:
    """Generates mazes with a randomized Prim algorithm.

    Cell nodes sit at odd row/column indices; even indices hold walls or
    passages between adjacent cells.
    """

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.memory = []
        self.cell_grid = []
        self._rows = 0
        self._cols = 0

    def _cell(self, r, c):
        return self.cell_grid[r * self._cols + c]

    def _push_walls(self, r, c):
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < self._rows and 0 <= nc < self._cols:
                if not self._cell(nr, nc).visited:
                    self.memory.append((r, c, dr, dc))

    def generate(self, size, start_point=None):
        """Generate a maze.

        Returns a dict with maze_matrix (int32), start_point, end_point and
        generation_time. Raises ValueError/TypeError for invalid input.
        """
        height, width = validate_size(size, minimum=2)
        start = normalize_coordinate(
            DEFAULT_START_PRIM if start_point is None else start_point, "start_point"
        )
        validate_in_bounds(start, (height, width), "start_point")

        began = time.perf_counter()
        self._rows = node_count(height, 1)
        self._cols = node_count(width, 1)
        self.cell_grid = [
            Cell(r, c) for r in range(self._rows) for c in range(self._cols)
        ]

        sr = snap_to_node(start[0], self._rows, 1)
        sc = snap_to_node(start[1], self._cols, 1)
        start_r = (sr - 1) // 2
        start_c = (sc - 1) // 2

        self._cell(start_r, start_c).visited = True
        self.memory = []
        self._push_walls(start_r, start_c)

        while self.memory:
            idx = self._rng.randrange(len(self.memory))
            self.memory[idx], self.memory[-1] = self.memory[-1], self.memory[idx]
            r, c, dr, dc = self.memory.pop()
            nr, nc = r + dr, c + dc
            if self._cell(nr, nc).visited:
                continue
            current = self._cell(r, c)
            neighbour = self._cell(nr, nc)
            setattr(current, _WALL_ATTR[(dr, dc)], False)
            opp = _OPPOSITE[(dr, dc)]
            setattr(neighbour, _WALL_ATTR[opp], False)
            neighbour.visited = True
            self._push_walls(nr, nc)

        maze = self._to_maze(height, width)
        end = farthest_cell(maze, (sr, sc))
        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": maze,
            "start_point": [sr, sc],
            "end_point": end,
            "generation_time": elapsed,
        }

    def _to_maze(self, height, width):
        """Convert the wall-status grid into a standard 0/1 maze matrix (1 = path)."""
        maze = np.zeros((height, width), dtype=np.int32)
        for cell in self.cell_grid:
            pr = 1 + 2 * cell.row
            pc = 1 + 2 * cell.column
            maze[pr, pc] = PATH_VALUE
            if not cell.wall_right:
                maze[pr, pc + 1] = PATH_VALUE
            if not cell.wall_bottom:
                maze[pr + 1, pc] = PATH_VALUE
        return maze
