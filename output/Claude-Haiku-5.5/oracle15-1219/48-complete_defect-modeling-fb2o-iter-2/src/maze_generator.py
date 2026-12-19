"""Maze generation facade: DFS/PRIM generation and wall removal."""

import random
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import validate_generation_args
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_validator import MazeValidator, count_components, open_neighbors


class MazeGenerator:
    """Generates mazes and post-processes them by removing walls.

    Generated matrices use 0 for passages and 1 for walls. Start and end
    coordinates in the result are matrix coordinates [row, column].
    """

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed: Optional[int] = None) -> None:
        self._seed = seed
        self._rng = random.Random(seed)
        self.last_removal_report: Dict[str, Any] = {}

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "algorithm": None,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": message,
        }

    def _normalize_algorithm(self, algorithm: Any) -> str:
        if not isinstance(algorithm, str):
            raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
        name = algorithm.strip().lower()
        if name not in self.SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"unsupported generation algorithm {algorithm!r}; "
                f"supported: {', '.join(self.SUPPORTED_ALGORITHMS)}"
            )
        return name

    def generate(self, algorithm: str, size: int, start_point: Any = None,
                 seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of logical cells per side (matrix is (2*size+1) square).
            start_point: starting cell [row, column], default [0, 0].
            seed: optional random seed for reproducible output.

        Returns a dict with keys success, algorithm, size, maze_matrix,
        start_point, end_point, generation_time and error.
        """
        try:
            name = self._normalize_algorithm(algorithm)
            size_int, start = validate_generation_args(size, start_point)
            rng = random.Random(seed) if seed is not None else self._rng
            generator_cls = DFSGenerator if name == "dfs" else PrimGenerator
            generator = generator_cls(size_int, [start[0], start[1]], rng=rng)
            result = generator.generate()
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))
        except Exception as exc:  # defensive: never crash the caller
            return self._failure(f"unexpected error during generation: {exc}")
        return {
            "success": True,
            "algorithm": name,
            "size": size_int,
            "maze_matrix": result["maze_matrix"],
            "start_point": result["start_point"],
            "end_point": result["end_point"],
            "generation_time": result["generation_time"],
            "error": None,
        }

    def remove_walls(self, maze_matrix: Any, wall_count: int,
                     seed: Optional[int] = None) -> np.ndarray:
        """Randomly remove interior walls while preserving connectivity.

        Only walls with at least two passage neighbours are candidates, so the
        outer border is never opened. Removing walls cannot split passage
        regions, and the result is verified to have no more regions than the
        input. Raises ValueError/TypeError for invalid input.

        The removal statistics are stored in ``last_removal_report``.
        """
        maze, errors = MazeValidator().check_matrix(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must not be negative, got {wall_count}")

        rng = random.Random(seed) if seed is not None else self._rng
        rows, cols = maze.shape
        walls_before = int(np.count_nonzero(maze == 1))
        components_before = count_components(maze)

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == 1 and len(open_neighbors(maze, (r, c))) >= 2:
                    candidates.append((r, c))
        rng.shuffle(candidates)

        result = maze.copy()
        removed = 0
        for cell in candidates:
            if removed >= int(wall_count):
                break
            result[cell] = 0
            removed += 1

        connected_after = count_components(result) <= components_before
        if not connected_after:
            result = maze.copy()
            removed = 0

        walls_after = int(np.count_nonzero(result == 1))
        verified = (walls_before - walls_after) == removed and walls_after < walls_before or removed == 0
        self.last_removal_report = {
            "requested": int(wall_count),
            "removed": removed,
            "walls_before": walls_before,
            "walls_after": walls_after,
            "connectivity_preserved": connected_after,
            "verified": bool(verified and connected_after),
        }
        return result
