"""Depth-first (recursive backtracker) maze generation."""

import numpy as np

from common import DIRECTIONS, grid_cells, node_index


class DFSGenerator:
    """Generates a perfect maze (acyclic and connected) using randomized DFS."""

    name = "dfs"

    def generate(self, height, width, start_point, rng):
        """Generate a maze.

        Args:
            height: matrix rows.
            width: matrix columns.
            start_point: in-bounds matrix coordinate (tuple) for the DFS root.
            rng: numpy random Generator.

        Returns:
            (maze_matrix uint8, start_point list, end_point list)
        """
        cells_r, cells_c = grid_cells(height, width)
        maze = np.ones((height, width), dtype=np.uint8)
        # maze_state: visit status of each logical cell.
        maze_state = np.zeros((cells_r, cells_c), dtype=np.bool_)

        start_i, start_j = node_index(start_point, height, width)
        maze_state[start_i, start_j] = True
        maze[2 * start_i, 2 * start_j] = 0

        # memory: DFS stack of visited cells used for backtracking.
        memory = [(start_i, start_j)]
        while memory:
            ci, cj = memory[-1]
            candidates = []
            for d_row, d_col in DIRECTIONS:
                ni, nj = ci + d_row, cj + d_col
                if 0 <= ni < cells_r and 0 <= nj < cells_c and not maze_state[ni, nj]:
                    candidates.append((ni, nj))
            if not candidates:
                memory.pop()
                continue
            ni, nj = candidates[int(rng.integers(len(candidates)))]
            maze_state[ni, nj] = True
            # Open the wall between the two cells, then the cell itself.
            maze[ci + ni, cj + nj] = 0
            maze[2 * ni, 2 * nj] = 0
            memory.append((ni, nj))

        end_point = [2 * (cells_r - 1), 2 * (cells_c - 1)]
        return maze, [2 * start_i, 2 * start_j], end_point
