"""Maze generation facade and wall-removal post-processing."""

import numpy as np

from algorithms.common import check_maze_matrix, count_components, normalize_point
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config


class WallRemover:
    """Removes a number of interior walls while keeping the maze connected.

    Only walls separating two open cells are candidates, so removal can only
    add connections and never disconnects open regions.

    Attributes:
        wall_count: requested number of walls to remove.
        removed_count: number of walls actually removed in the last call.
    """

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else np.random.default_rng()
        self.wall_count = 0
        self.removed_count = 0

    def remove(self, maze_matrix, wall_count):
        """Return a copy of the maze with up to ``wall_count`` walls removed."""
        maze = check_maze_matrix(maze_matrix).copy()
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")
        self.wall_count = int(wall_count)
        self.removed_count = 0

        height, width = maze.shape
        if height < 3 or width < 3:
            return maze

        walls_before = int(maze.sum())
        components_before = count_components(maze)

        inner = maze[1:-1, 1:-1]
        left = maze[1:-1, :-2]
        right = maze[1:-1, 2:]
        up = maze[:-2, 1:-1]
        down = maze[2:, 1:-1]
        horizontal = (left == 0) & (right == 0)
        vertical = (up == 0) & (down == 0)
        candidates = np.argwhere((inner == 1) & (horizontal | vertical))

        to_remove = min(self.wall_count, len(candidates))
        if to_remove > 0:
            chosen = candidates[
                self.rng.choice(len(candidates), size=to_remove, replace=False)
            ]
            for row, col in chosen:
                maze[int(row) + 1, int(col) + 1] = 0
        self.removed_count = to_remove

        walls_after = int(maze.sum())
        if walls_before - walls_after != to_remove:
            raise RuntimeError("wall removal verification failed: wall count mismatch")
        if count_components(maze) > components_before:
            raise RuntimeError("wall removal disconnected the maze")
        return maze


class MazeGenerator:
    """Generates mazes with DFS or Prim and applies post-processing.

    Attributes:
        config: Config instance providing default settings.
        rng: numpy random Generator used for all randomness.
    """

    GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}

    def __init__(self, config=None, seed=None):
        self.config = config if config is not None else Config()
        if seed is None:
            seed = self.config.get("random_seed")
        self.rng = np.random.default_rng(seed)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        algorithm: "dfs" or "prim". size: cells per side (positive int).
        start_point: starting cell [row, col] (default [0, 0]).

        Returns dict with success, error, maze_matrix (uint8, values 0/1),
        start_point and end_point (matrix coordinates), generation_time.
        """
        result = {
            "success": False,
            "error": None,
            "algorithm": None,
            "size": size,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self.GENERATORS:
            result["error"] = (
                f"unsupported generation algorithm {algorithm!r}; choose from dfs, prim"
            )
            return result
        if start_point is None:
            start_point = self.config.get("default_start_point", [0, 0])
        try:
            generator = self.GENERATORS[name](size, start_point, rng=self.rng)
            output = generator.generate()
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        result.update(
            {
                "success": True,
                "algorithm": name,
                "maze_matrix": output["maze_matrix"].astype(np.uint8),
                "start_point": output["start_point"],
                "end_point": output["end_point"],
                "generation_time": output["generation_time"],
            }
        )
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Remove walls from a maze and return the optimized uint8 matrix.

        Raises ValueError for invalid input.
        """
        remover = WallRemover(rng=self.rng)
        return remover.remove(maze_matrix, wall_count)
