"""High-level maze generation facade with wall removal support."""

import random
from typing import Dict, Optional

import numpy as np

from algorithms.common import reachable_cells
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_validator import MazeValidator

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}


class MazeGenerator:
    """Facade that generates mazes with DFS or PRIM and post-processes them."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng: random.Random = random.Random(seed)
        self.validator = MazeValidator()
        self.last_removal_report: Dict = {}

    def generate(self, algorithm, size, start_point=None) -> dict:
        """Generate a maze.

        Returns a dict with keys: success, algorithm, size, maze_matrix,
        start_point, end_point, generation_time, error. On failure,
        maze_matrix is None and error describes the problem.
        """
        result = {
            "success": False,
            "algorithm": algorithm,
            "size": size,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        try:
            key = algorithm.strip().lower() if isinstance(algorithm, str) else None
            if key not in GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; expected 'dfs' or 'prim'"
                )
            generator = GENERATORS[key](size, start_point, rng=self.rng)
            output = generator.generate()
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        result.update(
            success=True,
            algorithm=key,
            size=generator.size,
            maze_matrix=output["maze_matrix"],
            start_point=output["start_point"],
            end_point=output["end_point"],
            generation_time=output["generation_time"],
        )
        return result

    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Randomly turn ``wall_count`` interior walls into paths.

        Only interior walls (not the outer border) are candidates. If fewer
        candidates exist than requested, all candidates are removed. Returns a
        new matrix; the input is not modified. Connectivity before and after is
        recorded in ``last_removal_report``.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        errors = self.validator.check_format(maze_matrix)
        if errors:
            raise ValueError("invalid maze_matrix: " + "; ".join(errors))

        original = np.asarray(maze_matrix)
        maze = original.copy()
        rows, cols = maze.shape
        interior = np.argwhere(maze[1:rows - 1, 1:cols - 1] == 1) + 1
        candidates = [(int(r), int(c)) for r, c in interior]
        k = min(int(wall_count), len(candidates))
        chosen = self.rng.sample(candidates, k) if k > 0 else []
        for r, c in chosen:
            maze[r, c] = 0

        removed = int(np.sum(original == 1) - np.sum(maze == 1))
        self.last_removal_report = {
            "requested": int(wall_count),
            "removed": removed,
            "connected_before": self._is_connected(original),
            "connected_after": self._is_connected(maze),
        }
        return maze

    @staticmethod
    def _is_connected(maze: np.ndarray) -> bool:
        open_cells = np.argwhere(maze == 0)
        if len(open_cells) == 0:
            return False
        origin = (int(open_cells[0][0]), int(open_cells[0][1]))
        return len(reachable_cells(maze, origin)) == len(open_cells)
