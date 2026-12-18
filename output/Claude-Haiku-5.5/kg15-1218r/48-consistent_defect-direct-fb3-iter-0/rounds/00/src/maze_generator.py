"""Maze generation facade and wall-removal post-processing."""

import random
import time

import numpy as np

from algorithms.common import _is_int, bfs_distances, prepare_maze
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DFS_DEFAULT_START, GENERATOR_ALGORITHMS, PRIM_DEFAULT_START


class MazeGenerator:
    """Creates mazes with the supported algorithms and removes walls."""

    def __init__(self):
        self._generators = {
            "dfs": (DFSGenerator(), DFS_DEFAULT_START),
            "prim": (PrimGenerator(), PRIM_DEFAULT_START),
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze with the chosen algorithm ("dfs" or "prim").

        Args:
            algorithm: generator name.
            size: int or [rows, cols].
            start_point: optional [row, col] start; defaults depend on algorithm.
            seed: optional integer seed for reproducible mazes.

        Returns:
            dict with keys maze_matrix, start_point, end_point,
            generation_time, algorithm, success and error. On failure the
            matrix and points are None and error describes the problem.
        """
        key = algorithm.strip().lower() if isinstance(algorithm, str) else algorithm
        if key not in self._generators:
            return self._error(
                f"unsupported generation algorithm {algorithm!r}; "
                f"expected one of {', '.join(GENERATOR_ALGORITHMS)}",
                key,
            )
        generator, _default = self._generators[key]
        try:
            result = generator.generate(size, start_point, rng=random.Random(seed))
        except (TypeError, ValueError) as exc:
            return self._error(str(exc), key)
        except Exception as exc:  # pragma: no cover - defensive guard
            return self._error(f"generation failed: {exc}", key)

        result["algorithm"] = key
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove wall_count walls that separate two path cells.

        Only interior walls with path cells on opposite sides (vertically or
        horizontally) are candidates. Removing walls never disconnects the
        maze, and connectivity is verified after removal.

        Args:
            maze_matrix: 2-D maze matrix (0 = path, 1 = wall).
            wall_count: number of walls to remove (non-negative integer).
            seed: optional random seed.

        Returns:
            Optimised maze matrix (numpy.ndarray, same dtype as the input).

        Raises:
            TypeError: for wrong input types.
            ValueError: for invalid matrices or negative wall counts.
        """
        maze = prepare_maze(maze_matrix)
        if not _is_int(wall_count):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        rows, cols = maze.shape
        result = maze.copy()
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] != 1:
                    continue
                vertical = result[r - 1, c] == 0 and result[r + 1, c] == 0
                horizontal = result[r, c - 1] == 0 and result[r, c + 1] == 0
                if vertical or horizontal:
                    candidates.append((r, c))

        rng = random.Random(seed)
        count = min(int(wall_count), len(candidates))
        chosen = rng.sample(candidates, count) if count > 0 else []

        open_cells = np.argwhere(maze == 0)
        if len(open_cells) == 0:
            return result
        origin = (int(open_cells[0][0]), int(open_cells[0][1]))
        before = len(bfs_distances(maze, origin))

        for r, c in chosen:
            result[r, c] = 0

        after = len(bfs_distances(result, origin))
        if after < before:
            # Should never happen since only passages are opened; keep original.
            return maze.copy()
        return result

    @staticmethod
    def _error(message, algorithm):
        return {
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": algorithm,
            "success": False,
            "error": message,
        }
