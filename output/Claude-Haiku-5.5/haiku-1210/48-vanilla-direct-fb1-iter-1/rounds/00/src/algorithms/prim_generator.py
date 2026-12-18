"""Prim's algorithm based maze generation."""

import numpy as np

from common import grid_cells, node_index

# Each cell carries a vector of depth 5:
#   index 0: visit flag (1 = visited)
#   index 1: wall up, index 2: wall down, index 3: wall left, index 4: wall right
#   (wall status: 1 = wall present, 0 = opened)
# Tuples: (d_row, d_col, own_wall_index, opposite_wall_index)
_MOVES = (
    (-1, 0, 1, 2),
    (1, 0, 2, 1),
    (0, -1, 3, 4),
    (0, 1, 4, 3),
)


class PrimGenerator:
    """Generates a perfect maze using randomized Prim's algorithm."""

    name = "prim"

    def generate(self, height, width, start_point, rng):
        """Generate a maze.

        Args:
            height: matrix rows.
            width: matrix columns.
            start_point: in-bounds matrix coordinate (tuple) for the start cell.
            rng: numpy random Generator.

        Returns:
            (maze_matrix uint8, start_point list, end_point list)
        """
        cells_r, cells_c = grid_cells(height, width)
        # Cell state vector of depth 5 for every logical cell.
        cell_info = np.zeros((cells_r, cells_c, 5), dtype=np.uint8)
        cell_info[:, :, 1:] = 1  # all walls initially present

        start_i, start_j = node_index(start_point, height, width)
        cell_info[start_i, start_j, 0] = 1

        # memory: list of candidate walls (frontier edges) that may be opened.
        memory = []
        self._add_frontier(memory, cell_info, start_i, start_j, cells_r, cells_c)

        while memory:
            index = int(rng.integers(len(memory)))
            memory[index], memory[-1] = memory[-1], memory[index]
            ci, cj, ni, nj, own_idx, opp_idx = memory.pop()
            if cell_info[ni, nj, 0]:
                continue
            # Open the wall shared by both cells.
            cell_info[ci, cj, own_idx] = 0
            cell_info[ni, nj, opp_idx] = 0
            cell_info[ni, nj, 0] = 1
            self._add_frontier(memory, cell_info, ni, nj, cells_r, cells_c)

        # Convert the wall status matrix into the standard maze format.
        maze = np.ones((height, width), dtype=np.uint8)
        for i in range(cells_r):
            for j in range(cells_c):
                maze[2 * i, 2 * j] = 0
                if cell_info[i, j, 2] == 0:
                    maze[2 * i + 1, 2 * j] = 0
                if cell_info[i, j, 4] == 0:
                    maze[2 * i, 2 * j + 1] = 0

        end_point = [2 * (cells_r - 1), 2 * (cells_c - 1)]
        return maze, [2 * start_i, 2 * start_j], end_point

    @staticmethod
    def _add_frontier(memory, cell_info, i, j, cells_r, cells_c):
        """Add all walls of cell (i, j) leading to in-grid neighbours to memory."""
        for d_row, d_col, own_idx, opp_idx in _MOVES:
            ni, nj = i + d_row, j + d_col
            if 0 <= ni < cells_r and 0 <= nj < cells_c and not cell_info[ni, nj, 0]:
                memory.append((i, j, ni, nj, own_idx, opp_idx))
