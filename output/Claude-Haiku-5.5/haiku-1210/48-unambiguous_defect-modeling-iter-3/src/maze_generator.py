"""Maze generation facade with optional wall removal post-processing."""

import numpy as np

from algorithms.common import OPEN, WALL, count_open_components, validate_matrix
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator


class MazeGenerator:
    """Generate mazes with DFS or Prim and post-process them.

    Attributes:
        rng: numpy random generator shared by the generators.
        last_removed_count: number of walls removed by the last removal.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)
        self.last_removed_count = 0

    def generate(self, algorithm, size, start_point=None, wall_count=0):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: number of cells per side; the matrix is (2*size+1) square.
            start_point: starting cell [row, col] (default [0, 0]).
            wall_count: number of walls to remove after generation.

        Returns:
            dict with success, maze_matrix, start_point, end_point,
            generation_time, walls_removed, error.
        """
        result = {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "walls_removed": 0,
            "error": None,
        }
        try:
            name = algorithm.lower() if isinstance(algorithm, str) else None
            if name not in self.SUPPORTED_ALGORITHMS:
                raise ValueError(f"unsupported algorithm {algorithm!r}; "
                                 f"choose from {self.SUPPORTED_ALGORITHMS}")
            if start_point is None:
                start_point = [0, 0]
            if name == "dfs":
                generator = DFSGenerator(rng=self.rng)
            else:
                generator = PrimGenerator(rng=self.rng)
            output = generator.generate(size, start_point)
            maze = output["maze_matrix"]
            removed = 0
            if wall_count:
                maze = self.remove_walls(maze, wall_count)
                removed = self.last_removed_count
            result.update({
                "success": True,
                "maze_matrix": maze,
                "start_point": output["start_point"],
                "end_point": output["end_point"],
                "generation_time": output["generation_time"],
                "walls_removed": removed,
            })
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        except Exception as exc:  # pragma: no cover - defensive
            result["error"] = f"unexpected error during generation: {exc}"
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Randomly remove interior walls while keeping the maze connected.

        A wall is removable when it separates two open cells horizontally or
        vertically. Border walls are never removed. The number of removed
        walls is capped by the number of removable candidates.

        Args:
            maze_matrix: original maze matrix.
            wall_count: number of walls to remove (non-negative int).

        Returns:
            New uint8 maze matrix with the walls removed.

        Raises:
            ValueError / TypeError for invalid inputs.
        """
        arr, errors = validate_matrix(maze_matrix)
        if errors:
            raise ValueError("invalid maze matrix: " + "; ".join(errors))
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        result = arr.copy()
        rows, cols = result.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] != WALL:
                    continue
                vertical = result[r - 1, c] == OPEN and result[r + 1, c] == OPEN
                horizontal = result[r, c - 1] == OPEN and result[r, c + 1] == OPEN
                if vertical or horizontal:
                    candidates.append((r, c))

        self.last_removed_count = 0
        if wall_count == 0 or not candidates:
            return result

        components_before = count_open_components(result)
        order = self.rng.permutation(len(candidates))
        removed = 0
        for idx in order:
            if removed >= wall_count:
                break
            r, c = candidates[int(idx)]
            result[r, c] = OPEN
            removed += 1

        # Verify connectivity: opening walls must never split open regions.
        if count_open_components(result) > components_before:
            raise RuntimeError("wall removal disconnected the maze")
        self.last_removed_count = removed
        return result
