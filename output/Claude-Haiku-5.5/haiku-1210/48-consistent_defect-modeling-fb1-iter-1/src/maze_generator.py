"""Maze generation facade plus wall-removal post-processing."""

from __future__ import annotations

import random
import time
import warnings
from typing import Dict, List, Optional, Set

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.grid_utils import (
    PATH_VALUE,
    WALL_VALUE,
    Coord,
    as_int,
    count_components,
    farthest_point,
    is_in_bounds,
    normalize_point,
    normalize_size,
    open_neighbors,
    validate_maze_matrix,
)
from algorithms.prim_generator import PrimGenerator

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}
DEFAULT_START_POINTS: Dict[str, Coord] = {"dfs": (0, 0), "prim": (1, 1)}


class WallRemover:
    """Removes about wall_count walls from a maze.

    Preferred candidates are walls whose two opposite neighbours are both open
    (removing them creates a loop and never splits the maze). If there are not
    enough of those, walls with at least one open neighbour are used next; opening
    such a wall attaches it to an existing component and cannot disconnect the
    maze. Connectivity is verified after removal; if the component count ever
    increased, the original maze is returned unchanged.
    """

    def __init__(self, wall_count, seed: Optional[int] = None) -> None:
        self.wall_count = as_int(wall_count, "wall_count")
        if self.wall_count < 0:
            raise ValueError("wall_count must be non-negative")
        self.rng = random.Random(seed)
        self.removed_count = 0

    @staticmethod
    def find_candidates(maze: np.ndarray) -> List[Coord]:
        rows, cols = maze.shape
        candidates: List[Coord] = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if maze[row, col] != WALL_VALUE:
                    continue
                horizontal = maze[row, col - 1] == PATH_VALUE and maze[row, col + 1] == PATH_VALUE
                vertical = maze[row - 1, col] == PATH_VALUE and maze[row + 1, col] == PATH_VALUE
                if horizontal or vertical:
                    candidates.append((row, col))
        return candidates

    @staticmethod
    def find_secondary_candidates(maze: np.ndarray, primary: Set[Coord]) -> List[Coord]:
        rows, cols = maze.shape
        candidates: List[Coord] = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if maze[row, col] != WALL_VALUE or (row, col) in primary:
                    continue
                if open_neighbors(maze, (row, col)):
                    candidates.append((row, col))
        return candidates

    def remove(self, maze_matrix) -> np.ndarray:
        maze = validate_maze_matrix(maze_matrix)
        original = maze.copy()
        result = maze.copy()

        primary = self.find_candidates(original)
        take = min(self.wall_count, len(primary))
        chosen = self.rng.sample(primary, take) if take > 0 else []

        remaining = self.wall_count - take
        if remaining > 0:
            secondary = self.find_secondary_candidates(original, set(primary))
            extra = min(remaining, len(secondary))
            if extra > 0:
                chosen.extend(self.rng.sample(secondary, extra))

        components_before = count_components(original)
        removed = 0
        for row, col in chosen:
            if result[row, col] != WALL_VALUE:
                continue
            # Opening a wall is safe only if it touches an open cell (no new island).
            if not open_neighbors(result, (row, col)):
                continue
            result[row, col] = PATH_VALUE
            removed += 1

        if count_components(result) > components_before:
            self.removed_count = 0
            return original
        self.removed_count = removed
        return result


class MazeGenerator:
    """Generates mazes with the DFS or PRIM algorithm and removes walls."""

    def __init__(self, config=None) -> None:
        self.config = config
        self.seed = config.get("default_seed") if config is not None else None
        self.last_generator = None
        self.last_error: Optional[str] = None

    @staticmethod
    def _normalize_generator(algorithm) -> str:
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string: 'dfs' or 'prim'")
        key = algorithm.strip().lower()
        if key not in GENERATORS:
            raise ValueError(f"unsupported generation algorithm '{algorithm}'; choose 'dfs' or 'prim'")
        return key

    def generate(self, algorithm, size, start_point=None, seed=None) -> dict:
        """Generate a maze.

        Returns a dict with keys: success, algorithm, maze_matrix, start_point,
        end_point, generation_time (seconds), error.
        """
        result = {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        try:
            name = self._normalize_generator(algorithm)
            result["algorithm"] = name
            shape = normalize_size(size)
            if start_point is None:
                start = DEFAULT_START_POINTS[name]
                if not is_in_bounds(start, shape):
                    start = (0, 0)
            else:
                start = normalize_point(start_point, "start_point")
            if not is_in_bounds(start, shape):
                raise ValueError(f"start_point {list(start)} is outside the maze of size {shape}")

            seed_value = seed if seed is not None else self.seed
            began = time.perf_counter()
            generator = GENERATORS[name](shape, start, seed=seed_value)
            maze = generator.generate()
            elapsed = time.perf_counter() - began
            end = farthest_point(maze, start)
            self.last_generator = generator
            result.update(
                success=True,
                maze_matrix=maze,
                start_point=[start[0], start[1]],
                end_point=[end[0], end[1]],
                generation_time=float(elapsed),
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Remove about wall_count walls.

        Never raises for invalid input. On error the error message is stored in
        ``self.last_error``, a warning is emitted, and the input maze is returned
        unchanged as a numpy array (an empty array if no usable matrix was given).
        """
        self.last_error = None
        try:
            remover = WallRemover(wall_count, seed=self.seed)
            return remover.remove(maze_matrix)
        except (TypeError, ValueError) as exc:
            self.last_error = str(exc)
            warnings.warn(f"remove_walls failed: {exc}", RuntimeWarning, stacklevel=2)
            if isinstance(maze_matrix, np.ndarray):
                return maze_matrix.copy()
            try:
                return np.array(maze_matrix)
            except (TypeError, ValueError):
                return np.zeros((0, 0), dtype=np.uint8)
