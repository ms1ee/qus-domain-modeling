"""Depth-first search (recursive backtracker) maze generator."""

from algorithms.generator_utils import BaseMazeGenerator


class DFSGenerator(BaseMazeGenerator):
    """Generates a perfect maze by randomized depth-first carving.

    Attributes:
        size: (rows, cols) of the maze matrix.
        start_point: [row, col] starting coordinate (grid coordinates).
        memory: stack of cells used to record DFS state.
        maze_map: uint8 maze matrix (0 = open, 1 = wall).
        maze_state: boolean visit status matrix of the cell grid.
    """

    algorithm_name = "dfs"

    def _build(self):
        self.open_cell(self.start_cell)
        self.memory.append(self.start_cell)
        while self.memory:
            current = self.memory[-1]
            options = [
                neighbor
                for neighbor in self.cell_neighbors(current)
                if not self.maze_state[neighbor]
            ]
            if not options:
                self.memory.pop()
                continue
            chosen = options[self.rng.randrange(len(options))]
            self.carve_passage(current, chosen)
            self.open_cell(chosen)
            self.memory.append(chosen)
