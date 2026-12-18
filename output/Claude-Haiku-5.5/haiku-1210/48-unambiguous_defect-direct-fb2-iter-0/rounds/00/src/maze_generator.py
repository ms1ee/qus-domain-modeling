"""Maze generation and post-processing (wall removal)."""

import numpy as np

from algorithms.common import validate_size
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DEFAULT_START_POINT, PATH, SUPPORTED_GENERATORS, WALL
from maze_validator import MazeValidator, is_connected

GENERATORS = {"dfs": generate_dfs_maze, "prim": generate_prim_maze}


class MazeGenerator:
    """Generates perfect mazes and removes walls to create loops."""

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per dimension (int) or [rows, cols].
            start_point: starting cell [row, col] in cell coordinates (default [0, 0]).
            seed: optional integer seed for reproducibility.

        Returns:
            dict with keys: success (bool), error (str or None), algorithm, size,
            maze_matrix (uint8 ndarray of 0/1), start_point and end_point
            ([row, col] matrix coordinates), generation_time (seconds).
        """
        algo = algorithm.lower() if isinstance(algorithm, str) else None
        if algo not in GENERATORS:
            return self._failure(f"unsupported algorithm {algorithm!r}; expected one of {list(SUPPORTED_GENERATORS)}")
        try:
            rows, cols = validate_size(size)
            start = list(DEFAULT_START_POINT) if start_point is None else start_point
            rng = np.random.default_rng(seed)
            out = GENERATORS[algo](rows, cols, start, rng)
        except ValueError as exc:
            return self._failure(str(exc))
        except Exception as exc:
            return self._failure(f"unexpected error during generation: {exc}")

        return {
            "success": True,
            "error": None,
            "algorithm": algo,
            "size": [rows, cols],
            "maze_matrix": out["maze_matrix"],
            "start_point": out["start_point"],
            "end_point": out["end_point"],
            "generation_time": out["generation_time"],
        }

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls and return the optimised maze.

        Border walls are kept. After each removal the connectivity of the
        open cells is verified; a removal that breaks connectivity is reverted.

        Args:
            maze_matrix: 2-D 0/1 array.
            wall_count: number of walls to try to remove (non-negative int).
                Removes fewer if not enough interior walls are available.

        Returns:
            uint8 ndarray with the walls removed.

        Raises:
            ValueError for an invalid matrix or wall_count.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        report = MazeValidator().validate_structure(maze_matrix)
        if not report["valid"]:
            raise ValueError(f"invalid maze matrix: {report['error_message']}")

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        rows, cols = maze.shape
        if rows < 3 or cols < 3 or wall_count == 0:
            return maze

        baseline_connected = is_connected(maze)
        interior = np.argwhere(maze[1:-1, 1:-1] == WALL) + 1
        rng = np.random.default_rng()
        order = rng.permutation(len(interior))
        removed = 0
        for idx in order:
            if removed >= wall_count:
                break
            r, c = int(interior[idx][0]), int(interior[idx][1])
            maze[r, c] = PATH
            if baseline_connected and not is_connected(maze):
                maze[r, c] = WALL  # revert: removal would break connectivity
                continue
            removed += 1
        return maze

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "algorithm": None,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
