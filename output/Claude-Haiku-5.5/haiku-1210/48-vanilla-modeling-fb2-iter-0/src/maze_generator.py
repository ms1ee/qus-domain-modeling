"""Maze generation facade with post-processing (wall removal)."""

import random
import time

import numpy as np

from algorithms.common import (
    bfs_distance_map,
    count_open_components,
    ensure_maze_array,
    has_open_neighbor,
    normalize_point,
    validate_size,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config


class MazeGenerator:
    """Generates mazes with DFS or Prim and removes walls on request."""

    ALGORITHMS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, config=None):
        self.config = config if config is not None else Config()
        self.last_removed_count = 0

    @staticmethod
    def _normalize_algorithm(algorithm):
        if not isinstance(algorithm, str):
            raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
        key = algorithm.strip().lower()
        if key not in MazeGenerator.ALGORITHMS:
            raise ValueError(
                f"unsupported algorithm '{algorithm}'; choose from dfs, prim"
            )
        return key

    @staticmethod
    def find_end_point(maze_matrix, start_point):
        """Return the open cell farthest (by path distance) from start_point."""
        dist = bfs_distance_map(maze_matrix, start_point)
        idx = int(np.argmax(dist))
        r, c = np.unravel_index(idx, dist.shape)
        return [int(r), int(c)]

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: maze dimension (size x size).
            start_point: [row, column] start; defaults to config value [0, 0].
            seed: optional random seed for reproducibility.

        Returns:
            dict with keys maze_matrix, start_point, end_point, generation_time,
            algorithm, success, error.
        """
        result = {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": algorithm,
            "success": False,
            "error": None,
        }
        try:
            key = self._normalize_algorithm(algorithm)
            size = validate_size(size)
            if start_point is None:
                start_point = self.config.default_start_point
            start = normalize_point(start_point, "start_point")
            if not (0 <= start[0] < size and 0 <= start[1] < size):
                raise ValueError(
                    f"start_point {start} is out of bounds for maze size {size}"
                )
            rng = random.Random(seed)
            generator = self.ALGORITHMS[key](rng)
            began = time.perf_counter()
            maze = generator.generate(size, start)
            elapsed = time.perf_counter() - began
            end = self.find_end_point(maze, start)
            result.update(
                maze_matrix=maze,
                start_point=start,
                end_point=end,
                generation_time=elapsed,
                algorithm=key,
                success=True,
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove wall_count walls while keeping the maze connected.

        A wall is only removed when it touches at least one open cell, so the
        maze stays connected. The original matrix is not modified.

        Returns:
            numpy.ndarray (uint8) with the optimized maze.
        Raises:
            TypeError / ValueError for invalid inputs.
        """
        maze = ensure_maze_array(maze_matrix).astype(np.uint8)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(
            wall_count, (int, np.integer)
        ):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        candidates = [
            (r, c)
            for r in range(rows)
            for c in range(cols)
            if maze[r, c] == 1 and has_open_neighbor(maze, (r, c))
        ]
        rng = random.Random(seed)
        rng.shuffle(candidates)

        before = count_open_components(maze)
        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            if maze[r, c] == 1 and has_open_neighbor(maze, (r, c)):
                maze[r, c] = 0
                removed += 1

        after = count_open_components(maze)
        if after > before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        self.last_removed_count = removed
        return maze
