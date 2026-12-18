"""Maze generation facade and post-processing (wall removal)."""

import numpy as np

from algorithms.common import normalize_algorithm_name, validate_size
from algorithms.dfs_generator import generate_dfs
from algorithms.prim_generator import generate_prim
from maze_validator import MazeValidator


class MazeGenerator:
    """Generate mazes with DFS or PRIM and optionally remove walls."""

    def __init__(self, seed=None):
        self.seed = seed
        self.last_removed_count = 0
        self.last_requested_count = 0
        self._rng = np.random.default_rng(seed)
        self._validator = MazeValidator()
        self._generators = {"dfs": generate_dfs, "prim": generate_prim}

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a perfect maze.

        Args:
            algorithm: "dfs" or "prim".
            size: maze dimension (matrix is size x size, size >= 3).
            start_point: [row, col] start; None means [0, 0].
            seed: optional seed overriding the instance seed.

        Returns:
            dict with keys: success (bool), error (str or None), algorithm,
            maze_matrix (uint8 ndarray or None), start_point, end_point
            ([row, col] lists or None), generation_time (seconds), and
            memory_peak.
        """
        try:
            name = normalize_algorithm_name(algorithm)
            if name not in self._generators:
                raise ValueError(
                    f"unsupported generation algorithm '{algorithm}'; choose from dfs, prim"
                )
            size = validate_size(size)
            run_seed = seed if seed is not None else self.seed
            result = self._generators[name](size, start_point, seed=run_seed)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithm": algorithm,
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "memory_peak": 0,
            }
        result.update({"success": True, "error": None, "algorithm": name})
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove up to wall_count interior walls.

        Only interior walls whose opposite neighbours are both open are removed.
        Removing such a wall only adds an open cell between open cells, so the
        connectivity of the maze is preserved; it is verified after removal.

        Returns:
            numpy.ndarray (uint8) with the optimized maze.

        Raises:
            TypeError / ValueError for invalid input, invalid maze, or when
            walls were requested but none could be removed.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")
        report = self._validator.validate(maze_matrix)
        if not report["valid"]:
            raise ValueError(f"invalid maze: {report['message']}")

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        walls_before = int(np.sum(maze == 1))
        candidates = self._removable_candidates(maze)
        order = self._rng.permutation(len(candidates))

        removed = 0
        for idx in order:
            if removed >= wall_count:
                break
            r, c = candidates[int(idx)]
            if maze[r, c] == 1 and self._is_removable(maze, r, c):
                maze[r, c] = 0
                removed += 1

        walls_after = int(np.sum(maze == 1))
        if walls_before - walls_after != removed:
            raise ValueError("wall removal verification failed")
        if wall_count > 0 and removed == 0:
            raise ValueError(
                "no removable walls found: no interior wall has open cells on opposite sides"
            )
        verify = self._validator.validate(maze)
        if not verify["valid"]:
            raise ValueError(f"wall removal broke maze connectivity: {verify['message']}")

        self.last_requested_count = int(wall_count)
        self.last_removed_count = removed
        return maze

    @staticmethod
    def _removable_candidates(maze):
        rows, cols = maze.shape
        if rows < 3 or cols < 3:
            return []
        coords = np.argwhere(maze[1:-1, 1:-1] == 1) + 1
        return [(int(r), int(c)) for r, c in coords]

    @staticmethod
    def _is_removable(maze, r, c):
        vertical = maze[r - 1, c] == 0 and maze[r + 1, c] == 0
        horizontal = maze[r, c - 1] == 0 and maze[r, c + 1] == 0
        return bool(vertical or horizontal)
