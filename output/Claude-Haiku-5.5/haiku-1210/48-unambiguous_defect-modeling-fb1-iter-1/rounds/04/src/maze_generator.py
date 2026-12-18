"""Maze generation facade and wall-removal post-processing."""

import os
import random
import sys
from typing import Optional, Tuple

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np  # noqa: E402

from config import DEFAULT_START_POINT, DEFAULT_WALL_COUNT, PATH, WALL  # noqa: E402
from algorithms.common import (  # noqa: E402
    count_open_regions,
    find_removable_walls,
    normalize_matrix,
)
from algorithms.dfs_generator import DFSMazeGenerator  # noqa: E402
from algorithms.prim_generator import PrimMazeGenerator  # noqa: E402


class WallRemover:
    """Post-processes a maze by opening randomly chosen interior walls."""

    def __init__(self, wall_count: int = DEFAULT_WALL_COUNT, seed: Optional[int] = None):
        self.wall_count = wall_count
        self.rng = random.Random(seed)
        self.last_report = {}

    def remove(self, maze_matrix, wall_count: Optional[int] = None) -> Tuple[np.ndarray, dict]:
        """Remove up to wall_count walls and verify the result.

        Opening walls never disconnects open cells, so the number of open
        regions must not increase. Outer border walls are kept intact.

        Returns:
            (optimized_matrix, report) where report contains walls_before,
            walls_after, removed, requested and connectivity information.
        """
        count = self.wall_count if wall_count is None else wall_count
        if isinstance(count, bool) or not isinstance(count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if count < 0:
            raise ValueError(f"wall_count must be non-negative, got {count}")

        maze = normalize_matrix(maze_matrix)
        walls_before = int(np.count_nonzero(maze == WALL))
        regions_before = count_open_regions(maze)

        candidates = find_removable_walls(maze)
        k = min(int(count), len(candidates))
        chosen = self.rng.sample(candidates, k) if k > 0 else []

        result = maze.copy()
        for row, col in chosen:
            result[row, col] = PATH

        walls_after = int(np.count_nonzero(result == WALL))
        regions_after = count_open_regions(result)
        removed = walls_before - walls_after
        if removed != k:
            raise RuntimeError(f"wall removal verification failed: removed {removed} of {k}")
        if regions_after > regions_before:
            raise RuntimeError("wall removal disconnected the maze")

        report = {
            "requested": int(count),
            "removed": removed,
            "walls_before": walls_before,
            "walls_after": walls_after,
            "candidates": len(candidates),
            "open_regions_before": regions_before,
            "open_regions_after": regions_after,
            "connected": regions_after <= 1,
        }
        self.last_report = report
        return result, report


class MazeGenerator:
    """Front-end for maze generation algorithms and post-processing."""

    ALGORITHMS = {"dfs": DFSMazeGenerator, "prim": PrimMazeGenerator}

    def __init__(self, seed: Optional[int] = None):
        self.seed = seed
        self.last_removal_report = {}

    def generate(self, algorithm, size, start_point=None, seed=None) -> dict:
        """Generate a maze with the chosen algorithm ('dfs' or 'prim').

        Returns:
            Dict with success, error, algorithm, maze_matrix (uint8 ndarray),
            start_point, end_point and generation_time.
        """
        result = {
            "success": False,
            "error": None,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
        try:
            if not isinstance(algorithm, str):
                raise TypeError("algorithm name must be a string")
            key = algorithm.strip().lower()
            if key not in self.ALGORITHMS:
                raise ValueError(
                    f"unsupported generation algorithm '{algorithm}'; choose from: dfs, prim"
                )
            if start_point is None:
                start_point = list(DEFAULT_START_POINT)
            use_seed = seed if seed is not None else self.seed
            generator = self.ALGORITHMS[key](seed=use_seed)
            output = generator.generate(size, start_point)
            result.update(
                success=True,
                algorithm=key,
                maze_matrix=output["maze_matrix"],
                start_point=output["start_point"],
                end_point=output["end_point"],
                generation_time=output["generation_time"],
            )
        except Exception as exc:  # report errors instead of crashing
            result["error"] = str(exc) or type(exc).__name__
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None) -> np.ndarray:
        """Randomly remove walls from a maze and return the optimized matrix.

        Raises:
            TypeError / ValueError for invalid inputs.
        """
        remover = WallRemover(wall_count=wall_count,
                              seed=seed if seed is not None else self.seed)
        optimized, report = remover.remove(maze_matrix, wall_count)
        self.last_removal_report = report
        return optimized
