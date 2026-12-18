"""Maze generation facade and wall-removal post-processing."""

import random
from dataclasses import asdict, dataclass

import numpy as np

from algorithms.common import (
    NEIGHBOR_OFFSETS,
    normalize_maze_size,
    open_cells_connected,
    resolve_generation_start,
    validate_maze_matrix,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator

SUPPORTED_GENERATION_ALGORITHMS = ("dfs", "prim")


@dataclass
class GenerationStatistics:
    """Timing and identity information for a generated maze."""

    algorithm_name: str
    generation_time: float
    size: int

    def to_dict(self):
        """Convert to a plain dictionary."""
        return asdict(self)


class WallRemover:
    """Randomly opens walls while keeping the maze connected."""

    def __init__(self):
        self.wall_count = 0
        self.removed_count = 0

    def remove(self, maze_matrix, wall_count, rng=None):
        """Remove up to `wall_count` interior walls and return the new matrix.

        A removal is kept only if the open cells stay connected. Candidate walls
        must touch at least two open cells, so each removal creates a passage.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        wall_count = int(wall_count)
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rng = rng if rng is not None else random.Random()
        result = validate_maze_matrix(maze_matrix)
        if not open_cells_connected(result):
            raise ValueError("maze must be connected before walls can be removed")
        rows, cols = result.shape

        candidates = []
        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                if result[row, col] == 1:
                    open_touching = sum(
                        1 for d_row, d_col in NEIGHBOR_OFFSETS
                        if result[row + d_row, col + d_col] == 0
                    )
                    if open_touching >= 2:
                        candidates.append((row, col))
        rng.shuffle(candidates)

        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            result[row, col] = 0
            if open_cells_connected(result):
                removed += 1
            else:
                result[row, col] = 1

        self.wall_count = wall_count
        self.removed_count = removed
        return result


class MazeGenerator:
    """Facade that generates mazes with DFS or Prim and post-processes them."""

    def __init__(self, seed=None):
        self.seed = seed
        self.rng = random.Random(seed)
        self.last_statistics = None

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Returns a dict with keys: success, maze_matrix, start_point, end_point,
        generation_time, algorithm, statistics, error.
        """
        try:
            if not isinstance(algorithm, str):
                raise ValueError("algorithm must be a string")
            key = algorithm.lower()
            if key not in SUPPORTED_GENERATION_ALGORITHMS:
                raise ValueError(
                    f"unsupported generation algorithm '{algorithm}'; "
                    f"choose from {SUPPORTED_GENERATION_ALGORITHMS}"
                )
            n = normalize_maze_size(size)
            start = resolve_generation_start(start_point, n)
            rng = random.Random(seed) if seed is not None else self.rng

            if key == "dfs":
                matrix, elapsed = DFSGenerator().generate(n, start, rng)
            else:
                matrix, elapsed = PrimGenerator().generate(n, start, rng)

            end = (n - 1, n - 1)
            if start == end:
                end = (0, 0)
            stats = GenerationStatistics(algorithm_name=key, generation_time=float(elapsed), size=n)
            self.last_statistics = stats
            return {
                "success": True,
                "maze_matrix": matrix.astype(np.uint8),
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "generation_time": float(elapsed),
                "algorithm": key,
                "statistics": stats.to_dict(),
                "error": None,
            }
        except ValueError as exc:
            return {
                "success": False,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": algorithm,
                "statistics": None,
                "error": str(exc),
            }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Return a copy of maze_matrix with about `wall_count` walls opened.

        Raises ValueError with a descriptive message for invalid inputs.
        """
        rng = random.Random(seed) if seed is not None else self.rng
        remover = WallRemover()
        return remover.remove(maze_matrix, wall_count, rng)
