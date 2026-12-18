"""Maze generation facade and post-processing (wall removal)."""

import random

import numpy as np

from algorithms import dfs_generator, prim_generator
from algorithms._common import CELL_DIRECTIONS, count_components, ensure_maze_array
from config import normalize_generator_name, GENERATION_ALGORITHMS


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls from existing mazes."""

    def __init__(self):
        self._generators = {
            "dfs": dfs_generator.generate,
            "prim": prim_generator.generate,
        }

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

    def generate(self, algorithm, size, start_point=(0, 0), seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols) of the maze matrix.
            start_point: [row, col] starting point (default [0, 0]).
            seed: optional random seed.

        Returns:
            dict with maze_matrix (uint8 0/1 ndarray), start_point, end_point,
            generation_time (seconds), success and error. On invalid input the
            maze fields are None and error describes the problem.
        """
        key = normalize_generator_name(algorithm)
        if key is None:
            return self._failure(
                f"unsupported generation algorithm {algorithm!r}; "
                f"choose from {', '.join(GENERATION_ALGORITHMS)}"
            )
        try:
            result = self._generators[key](size, start_point, seed)
        except ValueError as exc:
            return self._failure(str(exc))
        except Exception as exc:  # defensive: never crash the caller
            return self._failure(f"maze generation failed: {exc}")
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove up to wall_count walls from a maze.

        Candidate walls are interior walls with at least two open orthogonal
        neighbours (e.g. walls between two corridor cells). Exactly
        min(wall_count, candidates) walls are opened. Connectivity of the open
        cells is verified after removal; if it were broken the original maze
        is returned unchanged would be incorrect, so a RuntimeError is raised.

        Returns:
            New uint8 maze matrix with the selected walls changed from 1 to 0.

        Raises:
            ValueError for an invalid maze or wall_count.
        """
        arr = ensure_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = np.array(arr, dtype=np.uint8, copy=True)
        height, width = result.shape
        components_before = count_components(result == 0)

        candidates = []
        for r in range(1, height - 1):
            for c in range(1, width - 1):
                if result[r, c] == 1:
                    open_neighbours = sum(
                        1 for dr, dc in CELL_DIRECTIONS if result[r + dr, c + dc] == 0
                    )
                    if open_neighbours >= 2:
                        candidates.append((r, c))

        rng = random.Random(seed)
        rng.shuffle(candidates)
        selected = candidates[: int(wall_count)]
        for r, c in selected:
            result[r, c] = 0

        if count_components(result == 0) > components_before:
            raise RuntimeError("wall removal broke maze connectivity")
        return result
