"""High-level maze generation API: generation and wall removal."""

import random
from typing import Any, Dict, Optional

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.grid_utils import count_components, open_neighbors
from algorithms.prim_generator import PrimGenerator
from config import DEFAULT_START_POINT, PATH, SUPPORTED_GENERATORS, WALL
from maze_validator import MazeValidator


class MazeGenerator:
    """Generate mazes with DFS or Prim and post-process them."""

    def __init__(self, seed: Optional[int] = None):
        """Create a generator.

        Args:
            seed: Optional seed for reproducible mazes.
        """
        self._rng = random.Random(seed)
        self._generators = {"dfs": DFSGenerator(), "prim": PrimGenerator()}
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=DEFAULT_START_POINT) -> Dict[str, Any]:
        """Generate a maze with the chosen algorithm.

        Args:
            algorithm: "dfs" or "prim".
            size: Maze dimensions, an int or (rows, cols).
            start_point: [row, column] start coordinate (default [0, 0]).

        Returns:
            On success: dict with success=True, maze_matrix (uint8 ndarray,
            values 0/1), start_point, end_point, generation_time and error=None.
            On failure: success=False, maze_matrix=None, start_point=None,
            end_point=None and a descriptive error message.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self._generators:
            return self._failure(
                f"unsupported algorithm {algorithm!r}; choose one of {list(SUPPORTED_GENERATORS)}"
            )
        try:
            result = self._generators[key].generate(size, start_point, rng=self._rng)
        except (ValueError, TypeError) as exc:
            return self._failure(str(exc))
        result["success"] = True
        result["error"] = None
        return result

    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Randomly remove interior walls to create loops.

        Only interior walls that have at least two open orthogonal neighbours
        are candidates, so the border is preserved and no dead end is
        created. Removing such walls never disconnects open regions; the
        connectivity is verified after removal.

        Args:
            maze_matrix: Original maze matrix.
            wall_count: Number of walls to remove (non-negative int).

        Returns:
            New uint8 maze matrix with walls removed.

        Raises:
            ValueError: If the input is invalid, no removable wall exists,
                or the post-removal verification fails.
        """
        maze, errors = MazeValidator.check_matrix(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)) or wall_count < 0:
            raise ValueError("wall_count must be a non-negative integer")

        height, width = maze.shape
        walls_before = int(np.count_nonzero(maze == WALL))
        components_before = count_components(maze)

        grid = maze.tolist()
        candidates = []
        for row in range(1, height - 1):
            for col in range(1, width - 1):
                if grid[row][col] == WALL and len(open_neighbors(grid, row, col)) >= 2:
                    candidates.append((row, col))
        self._rng.shuffle(candidates)

        result = maze.copy()
        removed = 0
        for row, col in candidates:
            if removed >= wall_count:
                break
            result[row, col] = PATH
            removed += 1

        if count_components(result) > components_before:
            raise ValueError("wall removal would disconnect the maze; verification failed")
        walls_after = int(np.count_nonzero(result == WALL))
        if walls_after != walls_before - removed:
            raise ValueError("wall removal verification failed: wall count mismatch")
        if wall_count > 0 and removed == 0:
            raise ValueError("no removable walls found in this maze")

        self.last_removed_count = removed
        return result

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        """Return the standard failure dictionary."""
        return {
            "success": False,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": message,
        }
