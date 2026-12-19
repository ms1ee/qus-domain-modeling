"""Randomized Prim's maze generation using a per-cell wall-status structure."""

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import normalize_size
from config import PATH_VALUE, WALL_VALUE

# Per-cell record layout: index 0 = visit flag, 1..4 = wall status (1 closed, 0 open).
VISITED = 0
UP, DOWN, LEFT, RIGHT = 1, 2, 3, 4
_OFFSETS = {UP: (-1, 0), DOWN: (1, 0), LEFT: (0, -1), RIGHT: (0, 1)}
_OPPOSITE = {UP: DOWN, DOWN: UP, LEFT: RIGHT, RIGHT: LEFT}


class PrimGenerator:
    """Generate a perfect maze with randomized Prim's algorithm.

    Cells sit at odd matrix indices (2i+1, 2j+1); the wall status matrix is
    converted into the standard 0/1 maze matrix afterwards.
    """

    def generate(self, size, rng: Optional[random.Random] = None) -> Dict[str, Any]:
        rows, cols = normalize_size(size)
        if rng is None:
            rng = random.Random()
        began = time.perf_counter()

        n_r, n_c = rows // 2, cols // 2
        cells = np.zeros((n_r, n_c, 5), dtype=np.uint8)
        cells[:, :, UP:RIGHT + 1] = 1  # all walls closed initially

        cells[0, 0, VISITED] = 1
        memory: List[Tuple[int, int, int]] = []  # frontier walls (cell_i, cell_j, wall)
        opened: List[Tuple[int, int, int]] = []  # opened walls, for bookkeeping
        self._push_frontier(cells, 0, 0, memory, n_r, n_c)

        while memory:
            idx = rng.randrange(len(memory))
            memory[idx], memory[-1] = memory[-1], memory[idx]
            ci, cj, wall = memory.pop()
            di, dj = _OFFSETS[wall]
            ni, nj = ci + di, cj + dj
            if cells[ni, nj, VISITED]:
                continue
            cells[ci, cj, wall] = 0
            cells[ni, nj, _OPPOSITE[wall]] = 0
            cells[ni, nj, VISITED] = 1
            opened.append((ci, cj, wall))
            self._push_frontier(cells, ni, nj, memory, n_r, n_c)

        maze = self._to_maze_matrix(cells, rows, cols, n_r, n_c)
        elapsed = time.perf_counter() - began
        return {
            "maze_matrix": maze,
            "wall_state": cells,
            "opened_walls": len(opened),
            "generation_time": elapsed,
        }

    @staticmethod
    def _push_frontier(cells, ci, cj, memory, n_r, n_c) -> None:
        for wall, (di, dj) in _OFFSETS.items():
            ni, nj = ci + di, cj + dj
            if 0 <= ni < n_r and 0 <= nj < n_c and cells[ci, cj, wall] == 1:
                memory.append((ci, cj, wall))

    @staticmethod
    def _to_maze_matrix(cells, rows, cols, n_r, n_c) -> np.ndarray:
        maze = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
        for i in range(n_r):
            for j in range(n_c):
                maze[2 * i + 1, 2 * j + 1] = PATH_VALUE
                if cells[i, j, DOWN] == 0:
                    maze[2 * i + 2, 2 * j + 1] = PATH_VALUE
                if cells[i, j, RIGHT] == 0:
                    maze[2 * i + 1, 2 * j + 2] = PATH_VALUE
        return maze
