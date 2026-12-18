"""High-level maze generation facade with wall-removal post-processing."""

import random

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_utils import (count_components, count_open_neighbors,
                        find_farthest_point, normalize_point, to_maze_array)


def _connect_start(maze, requested, anchor):
    """Open the requested start cell and connect it to the anchor cell.

    The requested cell and an L-shaped corridor to the anchor are opened so
    that the maze stays connected and the exact requested start is honored.
    """
    row, col = requested
    target_row, target_col = anchor
    maze[row, col] = 0
    step = 1 if target_row > row else -1
    while row != target_row:
        row += step
        maze[row, col] = 0
    step = 1 if target_col > col else -1
    while col != target_col:
        col += step
        maze[row, col] = 0


class MazeGenerator:
    """Generates mazes with DFS or Prim and optionally removes walls."""

    SUPPORTED_ALGORITHMS = ("dfs", "prim")

    def __init__(self):
        self.size = None
        self.start_point = None
        self.last_removed_count = 0
        self.last_statistics = None

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm_name": None,
            "walls_removed": 0,
            "statistics": None,
            "size": None,
        }

    def _normalize_algorithm(self, algorithm):
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string")
        name = algorithm.strip().lower()
        if name not in self.SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"unsupported algorithm '{algorithm}'; "
                f"choose from {list(self.SUPPORTED_ALGORITHMS)}")
        return name

    def generate(self, algorithm, size, start_point=None, wall_removal=0, seed=None):
        """Generate a maze.

        algorithm    : "dfs" | "prim"
        size         : int or (rows, columns); both must be >= 5
        start_point  : [row, column] start coordinates (default [0, 0])
        wall_removal : number of walls to randomly remove after generation
        seed         : optional random seed for reproducibility

        Returns a dict with keys success, error, maze_matrix, start_point,
        end_point, generation_time, algorithm_name, walls_removed, statistics, size.
        """
        try:
            name = self._normalize_algorithm(algorithm)
            if start_point is None:
                start_point = [0, 0]
            generator = DFSGenerator() if name == "dfs" else PrimGenerator()
            generated = generator.generate(size, start_point, seed)
            maze = generated["maze_matrix"]
            shape = maze.shape
            requested = normalize_point(start_point, shape, "start_point")
            anchor = (generated["start_point"][0], generated["start_point"][1])
            if requested != anchor:
                _connect_start(maze, requested, anchor)
            walls_removed = 0
            if wall_removal:
                maze = self.remove_walls(maze, wall_removal, seed=seed)
                walls_removed = self.last_removed_count
            end = find_farthest_point(maze, requested)
        except Exception as exc:
            return self._failure(str(exc))

        stats = {
            "generation_time": float(generated["generation_time"]),
            "algorithm_name": name,
        }
        self.size = shape
        self.start_point = [requested[0], requested[1]]
        self.last_statistics = stats
        return {
            "success": True,
            "error": None,
            "maze_matrix": maze,
            "start_point": [requested[0], requested[1]],
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": float(generated["generation_time"]),
            "algorithm_name": name,
            "walls_removed": int(walls_removed),
            "statistics": stats,
            "size": shape,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove up to wall_count interior walls.

        Candidates are interior walls adjacent to at least one open cell.
        Every removal is checked so that the open region keeps its number of
        connected components. Returns the optimized maze matrix. The number
        of removed walls is stored in self.last_removed_count and verified
        against the matrix.
        """
        arr = to_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        result = arr.copy()
        self.last_removed_count = 0
        if wall_count == 0:
            return result

        rows, cols = result.shape
        base_components = count_components(arr)
        rng = random.Random(seed)
        candidates = [
            (r, c)
            for r in range(1, rows - 1)
            for c in range(1, cols - 1)
            if result[r, c] == 1 and count_open_neighbors(result, r, c) >= 1
        ]
        rng.shuffle(candidates)

        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            if result[r, c] == 0 or count_open_neighbors(result, r, c) < 1:
                continue
            result[r, c] = 0
            if count_components(result) != base_components:
                result[r, c] = 1
                continue
            removed += 1

        original_walls = int(arr.sum(dtype=np.int64))
        remaining_walls = int(result.sum(dtype=np.int64))
        if original_walls - remaining_walls != removed:
            raise RuntimeError("wall removal verification failed")
        self.last_removed_count = removed
        return result
