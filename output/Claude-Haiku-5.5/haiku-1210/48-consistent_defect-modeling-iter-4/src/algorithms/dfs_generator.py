"""Depth-first search (recursive backtracker) maze generation."""

import numpy as np

from .lattice import DIRECTIONS, lattice_origin, lattice_shape, lattice_to_matrix


class DFSGenerator:
    """Generates a perfect maze using randomized depth-first search.

    Attributes:
        memory: stack of lattice cells recording the DFS state.
        maze_map: uint8 matrix, 0 for path and 1 for wall.
        maze_state: uint8 matrix recording visit status in matrix coordinates.
    """

    def __init__(self):
        self.memory = []
        self.maze_map = None
        self.maze_state = None

    def generate(self, size, start_point, rng):
        """Generate a maze.

        Args:
            size: (rows, columns) tuple of positive ints.
            start_point: [row, column] start coordinate.
            rng: random.Random instance used for random neighbour selection.

        Returns:
            (maze_matrix, start_point_list, end_point_list)
        """
        rows, cols = int(size[0]), int(size[1])
        sr, sc = int(start_point[0]), int(start_point[1])
        origin = lattice_origin((sr, sc))
        lat_rows, lat_cols = lattice_shape((rows, cols), origin)

        self.maze_map = np.ones((rows, cols), dtype=np.uint8)
        self.maze_state = np.zeros((rows, cols), dtype=np.uint8)
        visited = np.zeros((lat_rows, lat_cols), dtype=bool)

        def to_matrix(idx):
            return lattice_to_matrix(idx, origin)

        start_idx = (sr // 2, sc // 2)
        visited[start_idx] = True
        start_pos = to_matrix(start_idx)
        self.maze_map[start_pos] = 0
        self.maze_state[start_pos] = 1

        self.memory = [start_idx]
        last = start_idx
        while self.memory:
            r, c = self.memory[-1]
            options = []
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < lat_rows and 0 <= nc < lat_cols and not visited[nr, nc]:
                    options.append((nr, nc))
            if not options:
                self.memory.pop()
                continue
            nxt = options[rng.randrange(len(options))]
            visited[nxt] = True
            a = to_matrix((r, c))
            b = to_matrix(nxt)
            wall = ((a[0] + b[0]) // 2, (a[1] + b[1]) // 2)
            self.maze_map[wall] = 0
            self.maze_map[b] = 0
            self.maze_state[b] = 1
            self.memory.append(nxt)
            last = nxt

        end_pos = to_matrix(last)
        return self.maze_map, [sr, sc], [int(end_pos[0]), int(end_pos[1])]
