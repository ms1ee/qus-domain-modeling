"""Prim's algorithm maze generation based on a per-cell wall vector."""

import numpy as np

from .lattice import DIRECTIONS, lattice_origin, lattice_shape, lattice_to_matrix


class PrimGenerator:
    """Generates a perfect maze using randomized Prim's algorithm.

    The cell vector has shape (lattice_rows, lattice_cols, 5):
        index 0: visit flag (1 when visited)
        index 1..4: wall status up, right, down, left (1 = wall present)

    Attributes:
        memory: list of opened walls as (lattice_row, lattice_col, direction).
        cell_vector: numpy.ndarray described above.
    """

    def __init__(self):
        self.memory = []
        self.cell_vector = None

    def generate(self, size, start_point, rng):
        """Generate a maze.

        Args:
            size: (rows, columns) tuple of positive ints.
            start_point: [row, column] start coordinate.
            rng: random.Random instance used for random frontier selection.

        Returns:
            (maze_matrix int32 with 0 path / 1 wall, start_point_list, end_point_list)
        """
        rows, cols = int(size[0]), int(size[1])
        sr, sc = int(start_point[0]), int(start_point[1])
        origin = lattice_origin((sr, sc))
        lat_rows, lat_cols = lattice_shape((rows, cols), origin)

        cv = np.zeros((lat_rows, lat_cols, 5), dtype=np.uint8)
        cv[:, :, 1:] = 1
        self.cell_vector = cv

        def to_matrix(idx):
            return lattice_to_matrix(idx, origin)

        def in_lattice(r, c):
            return 0 <= r < lat_rows and 0 <= c < lat_cols

        def add_frontier(idx, frontier):
            r, c = idx
            for d, (dr, dc) in enumerate(DIRECTIONS):
                if in_lattice(r + dr, c + dc):
                    frontier.append((r, c, d))

        start_idx = (sr // 2, sc // 2)
        cv[start_idx[0], start_idx[1], 0] = 1
        frontier = []
        add_frontier(start_idx, frontier)
        self.memory = []
        last = start_idx

        while frontier:
            k = rng.randrange(len(frontier))
            frontier[k], frontier[-1] = frontier[-1], frontier[k]
            r, c, d = frontier.pop()
            dr, dc = DIRECTIONS[d]
            nr, nc = r + dr, c + dc
            if cv[nr, nc, 0]:
                continue
            cv[r, c, 1 + d] = 0
            cv[nr, nc, 1 + (d + 2) % 4] = 0
            cv[nr, nc, 0] = 1
            self.memory.append((r, c, d))
            add_frontier((nr, nc), frontier)
            last = (nr, nc)

        maze = np.ones((rows, cols), dtype=np.int32)
        for r in range(lat_rows):
            for c in range(lat_cols):
                if cv[r, c, 0]:
                    pos = to_matrix((r, c))
                    maze[pos] = 0
        for r, c, d in self.memory:
            dr, dc = DIRECTIONS[d]
            a = to_matrix((r, c))
            b = to_matrix((r + dr, c + dc))
            maze[(a[0] + b[0]) // 2, (a[1] + b[1]) // 2] = 0

        end_pos = to_matrix(last)
        return maze, [sr, sc], [int(end_pos[0]), int(end_pos[1])]
