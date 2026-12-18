"""Prim's algorithm maze generator."""

from algorithms.generator_utils import BaseMazeGenerator


class PrimGenerator(BaseMazeGenerator):
    """Generates a perfect maze by growing a tree from random frontier walls.

    Attributes:
        size: (rows, cols) of the maze matrix.
        start_point: [row, col] starting coordinate (grid coordinates).
        memory: list of frontier entries (visited_cell, candidate_cell).
        wall_flags: uint8 maze matrix where 1 marks walls.
        maze_state: boolean visit flags of the cell grid.
    """

    algorithm_name = "prim"

    def _build(self):
        self.open_cell(self.start_cell)
        self.wall_flags = self.maze_map
        self._add_frontier(self.start_cell)
        while self.memory:
            index = self.rng.randrange(len(self.memory))
            self.memory[index], self.memory[-1] = self.memory[-1], self.memory[index]
            source, target = self.memory.pop()
            if self.maze_state[target]:
                continue
            self.carve_passage(source, target)
            self.open_cell(target)
            self._add_frontier(target)

    def _add_frontier(self, cell):
        """Record walls leading from a visited cell to unvisited neighbors."""
        for neighbor in self.cell_neighbors(cell):
            if not self.maze_state[neighbor]:
                self.memory.append((cell, neighbor))
