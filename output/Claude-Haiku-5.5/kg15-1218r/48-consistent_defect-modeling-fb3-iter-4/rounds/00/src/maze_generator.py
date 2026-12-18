"""Maze generation facade and wall-removal post-processing."""

import random

import numpy as np

from algorithms.common import (as_int, check_maze_matrix, count_components,
                               normalize_size)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config


class WallRemover:
    """Randomly opens walls that separate two path cells."""

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.wall_count = 0

    def remove(self, maze_matrix, wall_count):
        """Return a copy of ``maze_matrix`` with up to ``wall_count`` walls opened.

        A wall qualifies when it has path cells (0) on two opposite sides.

        Raises:
            ValueError: for invalid matrix or negative/non-integer wall_count.
        """
        error = check_maze_matrix(maze_matrix)
        if error:
            raise ValueError(error)
        count = as_int(wall_count, "wall_count")
        if count < 0:
            raise ValueError("wall_count must be non-negative")
        self.wall_count = count

        result = np.array(maze_matrix, copy=True)
        rows, cols = result.shape
        candidates = []
        for row in range(rows):
            for col in range(cols):
                if result[row, col] != 1:
                    continue
                vertical = (0 < row < rows - 1 and result[row - 1, col] == 0
                            and result[row + 1, col] == 0)
                horizontal = (0 < col < cols - 1 and result[row, col - 1] == 0
                              and result[row, col + 1] == 0)
                if vertical or horizontal:
                    candidates.append((row, col))

        before = count_components(maze_matrix)
        selected = self._rng.sample(candidates, min(count, len(candidates)))
        for row, col in selected:
            result[row, col] = 0
        after = count_components(result)
        if after > before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        return result


class MazeGenerator:
    """Front-end for the DFS and Prim maze generators."""

    ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed=None, config=None):
        self.config = config if config is not None else Config()
        self._rng = random.Random(seed)
        self.algorithm_name = None
        self.size = None
        self.start_point = None
        self.generation_time = 0.0

    def _failure(self, name, message):
        return {
            "success": False,
            "algorithm": name,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error_message": message,
        }

    def _default_start(self, name, rows, cols):
        default = self.config.get(f"{name}_start_point",
                                  [0, 0] if name == "dfs" else [1, 1])
        row = min(int(default[0]), rows - 1)
        col = min(int(default[1]), cols - 1)
        return [max(row, 0), max(col, 0)]

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze with the chosen algorithm.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: optional [row, col]; defaults depend on the algorithm.

        Returns:
            dict with success, algorithm, maze_matrix, start_point, end_point,
            generation_time and error_message.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        if name not in self.ALGORITHMS:
            return self._failure(
                name, f"unsupported algorithm {algorithm!r}; choose from dfs, prim")
        try:
            rows, cols = normalize_size(size)
            if start_point is None:
                start_point = self._default_start(name, rows, cols)
            if name == "dfs":
                generator = DFSGenerator(rng=self._rng)
            else:
                generator = PrimGenerator(rng=self._rng)
            output = generator.generate((rows, cols), start_point)
        except ValueError as exc:
            return self._failure(name, str(exc))

        self.algorithm_name = name
        self.size = (rows, cols)
        self.start_point = output["start_point"]
        self.generation_time = output["generation_time"]
        output.update({"success": True, "algorithm": name, "error_message": None})
        return output

    def remove_walls(self, maze_matrix, wall_count):
        """Open ``wall_count`` random walls between path cells.

        Returns:
            numpy.ndarray with the same dtype and shape as the input.

        Raises:
            ValueError: for invalid matrix or wall_count.
        """
        return WallRemover(rng=self._rng).remove(maze_matrix, wall_count)
