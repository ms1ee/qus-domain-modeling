"""High-level maze generation and wall-removal facade."""

import random
from typing import Dict, Optional

import numpy as np

from algorithms.common import PASSAGE, WALL, count_components, prepare_maze
from algorithms.dfs_generator import DFSMazeGenerator
from algorithms.prim_generator import PrimMazeGenerator


class MazeGenerator:
    """Facade over the DFS and Prim generators plus wall post-processing."""

    SUPPORTED_ALGORITHMS = ("dfs", "prim")
    _GENERATORS = {"dfs": DFSMazeGenerator, "prim": PrimMazeGenerator}

    def __init__(self, seed: Optional[int] = None):
        self.seed = seed

    def generate(self, algorithm, size, start_point=(0, 0), seed=None) -> Dict[str, object]:
        """Generate a maze.

        Returns keys: success, maze_matrix, start_point, end_point,
        generation_time, algorithm, error. On failure maze_matrix is None
        and error describes the problem.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else str(algorithm)
        try:
            if name not in self._GENERATORS:
                raise ValueError(
                    f"unsupported algorithm '{algorithm}'; choose from "
                    f"{', '.join(self.SUPPORTED_ALGORITHMS)}")
            used_seed = seed if seed is not None else self.seed
            generator = self._GENERATORS[name](seed=used_seed)
            result = generator.generate(size, start_point)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "algorithm": name,
                    "maze_matrix": None, "start_point": None, "end_point": None,
                    "generation_time": 0.0}
        result.update({"success": True, "error": None, "algorithm": name})
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None) -> np.ndarray:
        """Randomly open wall_count interior walls and verify the result.

        Raises ValueError for invalid input or if verification fails.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must not be negative")
        try:
            maze = prepare_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid maze matrix: {exc}") from exc

        rows, cols = maze.shape
        connected_before = count_components(maze) <= 1
        candidates = [(r, c) for r in range(1, rows - 1) for c in range(1, cols - 1)
                      if maze[r, c] == WALL]
        if wall_count > len(candidates):
            raise ValueError(
                f"cannot remove {wall_count} walls: only {len(candidates)} interior walls exist")

        used_seed = seed if seed is not None else self.seed
        rng = random.Random(used_seed)
        chosen = rng.sample(candidates, int(wall_count))
        walls_before = int(np.count_nonzero(maze == WALL))
        for r, c in chosen:
            maze[r, c] = PASSAGE
        walls_after = int(np.count_nonzero(maze == WALL))

        if walls_before - walls_after != int(wall_count):
            raise ValueError("wall removal verification failed: wall count mismatch")
        connected_after = count_components(maze) <= 1
        if connected_before and not connected_after:
            raise ValueError("wall removal broke maze connectivity")
        return maze
