"""High-level maze generation and post-processing (wall removal)."""

import numpy as np

from algorithms.common import count_components, normalize_algorithm_name, validate_maze_matrix
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import Config


class MazeGenerator:
    """Facade for the DFS and PRIM generators plus wall removal.

    Errors never propagate out of generate(); they are reported through the
    returned dictionary's 'error' key.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, config=None):
        self.config = config if config is not None else Config()
        self.algorithm_name = None
        self.generation_time = 0.0
        self.last_removed_count = 0

    @staticmethod
    def _error_result(message):
        return {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": message,
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze with the chosen algorithm ("dfs" or "prim").

        Args:
            algorithm: algorithm name.
            size: int or (rows, cols) number of cells.
            start_point: optional [row, col]; defaults come from the configuration.
            seed: optional random seed for reproducibility.

        Returns:
            dict with success, algorithm, maze_matrix, start_point, end_point,
            generation_time, error.
        """
        try:
            name = normalize_algorithm_name(algorithm)
        except TypeError as exc:
            return self._error_result(str(exc))
        if name not in self.SUPPORTED_ALGORITHMS:
            return self._error_result(
                f"Unsupported generation algorithm '{algorithm}'; choose from {self.SUPPORTED_ALGORITHMS}"
            )
        try:
            if name == "dfs":
                start = start_point if start_point is not None else self.config.default_start_dfs
                result = DFSGenerator().generate(size, start_point=start, seed=seed)
            else:
                start = start_point if start_point is not None else self.config.default_start_prim
                result = PrimGenerator().generate(size, start_point=start, seed=seed)
        except (TypeError, ValueError) as exc:
            return self._error_result(str(exc))
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            return self._error_result(f"Maze generation failed: {exc}")

        self.algorithm_name = name
        self.generation_time = result["generation_time"]
        result["success"] = True
        result["algorithm"] = name
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove interior walls that lie between two adjacent path cells.

        Only walls with path cells on both opposite sides (left/right or
        top/bottom) and not on the outer border are candidates. The number of
        removed walls is min(wall_count, number of candidates). Connectivity is
        verified; if it were ever broken the original maze is returned.

        Args:
            maze_matrix: maze matrix (0 path, 1 wall).
            wall_count: number of walls to remove (non-negative int).
            seed: optional random seed.

        Returns:
            numpy.ndarray: optimized maze matrix (same shape and dtype).

        Raises:
            TypeError / ValueError with a descriptive message on invalid input.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        maze = validate_maze_matrix(maze_matrix)
        rows, cols = maze.shape
        grid = maze.tolist()

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if grid[r][c] != 1:
                    continue
                horizontal = grid[r][c - 1] == 0 and grid[r][c + 1] == 0
                vertical = grid[r - 1][c] == 0 and grid[r + 1][c] == 0
                if horizontal or vertical:
                    candidates.append((r, c))

        rng = np.random.default_rng(seed)
        count = min(int(wall_count), len(candidates))
        result = maze.copy()
        before = count_components(maze)
        if count > 0:
            chosen = rng.choice(len(candidates), size=count, replace=False)
            for index in chosen:
                r, c = candidates[int(index)]
                result[r, c] = 0
        if count_components(result) > before:
            result = maze.copy()
            count = 0
        self.last_removed_count = count
        return result
