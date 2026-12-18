"""Maze generation facade and wall-removal post-processing."""

from __future__ import annotations

import random

import numpy as np

from algorithms.base import generation_failure
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config
from maze_validator import check_maze_format, count_components

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}


class MazeGenerator:
    """Generate mazes with a selected algorithm and post-process them."""

    def __init__(self, config=None):
        self.config = config if config is not None else Config()
        self.last_generator = None
        self.last_removal_info = None

    def generate(self, algorithm, size, start_point=None, seed=None) -> dict:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: [row, col] starting point (default [0, 0]).
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys success, error, maze_matrix, start_point,
            end_point, generation_time, algorithm.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in GENERATORS:
            return generation_failure(
                str(algorithm), f"unsupported algorithm {algorithm!r}; expected 'dfs' or 'prim'"
            )
        if seed is None:
            seed = self.config.get("random_seed")
        generator = GENERATORS[name](rng=random.Random(seed))
        self.last_generator = generator
        try:
            return generator.generate(size, start_point)
        except Exception as exc:  # defensive: never crash the caller
            return generation_failure(name, f"generation failed: {exc}")

    def remove_walls(self, maze_matrix, wall_count, seed=None) -> np.ndarray:
        """Remove up to wall_count walls from a maze.

        A wall is removed only if at least one of its neighbours is open, so
        removal never creates a new disconnected region. The number of
        connected components is recorded before and after in
        self.last_removal_info.

        Returns:
            A new uint8 maze matrix with the selected walls opened.

        Raises:
            ValueError: if maze_matrix or wall_count is invalid.
        """
        errors = check_maze_format(maze_matrix)
        if errors:
            raise ValueError("invalid maze matrix: " + "; ".join(errors))
        if (
            isinstance(wall_count, bool)
            or not isinstance(wall_count, (int, np.integer))
            or wall_count < 0
        ):
            raise ValueError(f"wall_count must be a non-negative integer, got {wall_count!r}")

        if seed is None:
            seed = self.config.get("random_seed")
        rng = random.Random(seed)
        rows, cols = maze_matrix.shape
        result = np.array(maze_matrix, dtype=np.uint8, copy=True)
        components_before = count_components(result == 0)

        removed = 0
        while removed < wall_count:
            candidates = [(int(r), int(c)) for r, c in np.argwhere(result == 1)]
            if not candidates:
                break
            rng.shuffle(candidates)
            progress = False
            for r, c in candidates:
                if removed >= wall_count:
                    break
                has_open_neighbor = False
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < rows and 0 <= nc < cols and result[nr, nc] == 0:
                        has_open_neighbor = True
                        break
                if has_open_neighbor:
                    result[r, c] = 0
                    removed += 1
                    progress = True
            if not progress:
                break

        components_after = count_components(result == 0)
        self.last_removal_info = {
            "requested": int(wall_count),
            "removed": removed,
            "components_before": components_before,
            "components_after": components_after,
            "connectivity_preserved": components_after <= components_before,
        }
        return result
