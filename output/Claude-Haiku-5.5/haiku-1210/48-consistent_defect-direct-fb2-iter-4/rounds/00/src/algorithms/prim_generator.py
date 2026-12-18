"""Prim-style maze generation using a wall-status cell grid."""

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import farthest_open_cell, normalize_point, normalize_size
from config import DEFAULT_PRIM_START, PATH_VALUE, WALL_VALUE

# Directions as (row delta, col delta): up, right, down, left.
DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))
OPPOSITE = (2, 3, 0, 1)


class PrimGenerator:
    """Generate a perfect maze with randomized Prim's algorithm.

    Each cell is stored in a vector of depth 5:
    ``[visited, wall_up, wall_right, wall_down, wall_left]`` where a wall
    value of 1 means closed and 0 means open. The wall grid is then converted
    into the standard 0/1 maze matrix where cell (r, c) lives at (2r+1, 2c+1).
    """

    def generate(self, size: Any, start_point: Any = None, seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Returns a dict with ``maze_matrix`` (int32), ``start_point``,
        ``end_point`` and ``generation_time`` (seconds). Raises ValueError on
        invalid input.
        """
        rows, cols = normalize_size(size)
        start = normalize_point(DEFAULT_PRIM_START if start_point is None else start_point, "start_point")
        s_row, s_col = start
        if not (0 <= s_row < rows and 0 <= s_col < cols):
            raise ValueError(
                f"start_point {start} is out of bounds for maze of size {rows}x{cols}"
            )

        n_rows = (rows - 1) // 2
        n_cols = (cols - 1) // 2
        # Snap the start to the cell that contains it.
        c_row = min(max((s_row - 1) // 2, 0), n_rows - 1)
        c_col = min(max((s_col - 1) // 2, 0), n_cols - 1)

        rng = random.Random(seed)
        t0 = time.perf_counter()

        cells = np.zeros((n_rows, n_cols, 5), dtype=np.int32)
        cells[:, :, 1:] = 1  # all walls closed initially
        cells[c_row, c_col, 0] = 1

        frontier: List[Tuple[int, int, int]] = []  # candidate closed walls
        self._push_frontier(cells, frontier, c_row, c_col)
        memory: List[Tuple[int, int, int]] = []  # opened walls

        while frontier:
            idx = rng.randrange(len(frontier))
            frontier[idx], frontier[-1] = frontier[-1], frontier[idx]
            r, c, d = frontier.pop()
            d_row, d_col = DIRECTIONS[d]
            n_r, n_c = r + d_row, c + d_col
            if cells[n_r, n_c, 0]:
                continue  # neighbour already visited; wall stays closed
            cells[r, c, 1 + d] = 0
            cells[n_r, n_c, 1 + OPPOSITE[d]] = 0
            cells[n_r, n_c, 0] = 1
            memory.append((r, c, d))
            self._push_frontier(cells, frontier, n_r, n_c)

        maze_map = np.full((rows, cols), WALL_VALUE, dtype=np.int32)
        for r in range(n_rows):
            for c in range(n_cols):
                maze_map[2 * r + 1, 2 * c + 1] = PATH_VALUE
                if cells[r, c, 2] == 0:  # right wall open
                    maze_map[2 * r + 1, 2 * c + 2] = PATH_VALUE
                if cells[r, c, 3] == 0:  # down wall open
                    maze_map[2 * r + 2, 2 * c + 1] = PATH_VALUE

        start_out = [2 * c_row + 1, 2 * c_col + 1]
        end = farthest_open_cell(maze_map, start_out)
        elapsed = time.perf_counter() - t0

        return {
            "maze_matrix": maze_map,
            "start_point": start_out,
            "end_point": end,
            "generation_time": elapsed,
            "opened_walls": len(memory),
        }

    @staticmethod
    def _push_frontier(cells: np.ndarray, frontier: List[Tuple[int, int, int]], row: int, col: int) -> None:
        """Add the closed walls of a visited cell that lead to unvisited cells."""
        n_rows, n_cols = cells.shape[0], cells.shape[1]
        for d, (d_row, d_col) in enumerate(DIRECTIONS):
            n_r, n_c = row + d_row, col + d_col
            if 0 <= n_r < n_rows and 0 <= n_c < n_cols and not cells[n_r, n_c, 0]:
                frontier.append((row, col, d))
