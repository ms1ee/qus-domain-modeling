"""Maze generation facade and wall removal post-processing."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_validator import MazeValidator, count_open_components


class WallRemover:
    """Randomly removes interior walls while keeping the maze connected.

    Attributes:
        wall_count: requested number of walls to remove.
        removed_count: number of walls actually removed by the last call.
    """

    def __init__(self) -> None:
        self.wall_count: int = 0
        self.removed_count: int = 0
        self.validator = MazeValidator()

    def remove(self, maze_matrix, wall_count: int, seed: Optional[int] = None) -> np.ndarray:
        """Return a copy of maze_matrix with up to wall_count walls removed.

        Raises ValueError for invalid inputs. Removal is verified: the number of
        walls removed must match the reported count, and the number of connected
        open regions must never increase.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        validation = self.validator.validate(maze_matrix, check_reachability=False)
        if not validation["valid"]:
            raise ValueError("Invalid maze_matrix: " + "; ".join(validation["errors"]))

        self.wall_count = int(wall_count)
        maze = np.asarray(maze_matrix).astype(np.uint8).copy()
        rng = np.random.default_rng(seed)
        rows, cols = maze.shape

        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if maze[r, c] == 1
        ]
        walls_before = int(np.count_nonzero(maze == 1))
        self.removed_count = 0
        if not candidates or wall_count == 0:
            return maze

        components_before = count_open_components(maze == 0)
        order = rng.permutation(len(candidates))
        for index in order:
            if self.removed_count >= self.wall_count:
                break
            r, c = candidates[int(index)]
            maze[r, c] = 0
            if count_open_components(maze == 0) > components_before:
                maze[r, c] = 1  # Revert: would disconnect the maze.
                continue
            self.removed_count += 1

        walls_after = int(np.count_nonzero(maze == 1))
        if walls_before - walls_after != self.removed_count:
            raise RuntimeError("Wall removal verification failed: wall count mismatch")
        return maze


class MazeGenerator:
    """Facade for maze generation algorithms and post-processing.

    generate(...) returns a dict with keys:
        success (bool), error (str|None), algorithm (str),
        maze_matrix (ndarray|None), start_point (list|None),
        end_point (list|None), generation_time (float).
    """

    ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed: Optional[int] = None) -> None:
        self.seed = seed
        self.last_generation_time: float = 0.0
        self.wall_remover = WallRemover()

    def generate(self, algorithm: str, size: int, start_point=(0, 0), seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze with the named algorithm ("dfs" or "prim")."""
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self.ALGORITHMS:
            return self._failure(name, f"Unknown generation algorithm {algorithm!r}; choose from dfs, prim")
        generator = DFSGenerator() if name == "dfs" else PrimGenerator()
        try:
            result = generator.generate(size, start_point, seed=self.seed if seed is None else seed)
        except (ValueError, TypeError) as exc:
            return self._failure(name, str(exc))
        self.last_generation_time = result["generation_time"]
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "maze_matrix": result["maze_matrix"],
            "start_point": result["start_point"],
            "end_point": result["end_point"],
            "generation_time": result["generation_time"],
        }

    def remove_walls(self, maze_matrix, wall_count: int, seed: Optional[int] = None) -> np.ndarray:
        """Remove random walls while keeping connectivity.

        Raises ValueError with a descriptive message for invalid inputs.
        """
        return self.wall_remover.remove(maze_matrix, wall_count, seed=seed)

    @staticmethod
    def _failure(name, message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": name,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
