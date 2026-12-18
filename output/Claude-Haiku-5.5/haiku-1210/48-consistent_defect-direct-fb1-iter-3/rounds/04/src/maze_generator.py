"""Maze generation facade: generation algorithms and wall-removal post-processing."""

import random

import numpy as np

from algorithms.common import as_maze_array, is_integer
from algorithms.dfs_generator import generate_dfs_maze
from algorithms.prim_generator import generate_prim_maze
from config import DIRECTIONS


def _find_removable_walls(maze):
    """Return [row, col] positions of wall cells (1) lying between two path cells (0).

    A wall qualifies when its two opposite neighbours (horizontal or vertical)
    are both path cells (0). Border cells are never candidates.
    """
    rows, cols = maze.shape
    if rows < 3 or cols < 3:
        return []
    path = maze == 0
    horizontal = path[1:-1, :-2] & path[1:-1, 2:]
    vertical = path[:-2, 1:-1] & path[2:, 1:-1]
    wall = ~path[1:-1, 1:-1]
    rs, cs = np.nonzero(wall & (horizontal | vertical))
    return [(int(r) + 1, int(c) + 1) for r, c in zip(rs, cs)]


def _count_path_components(maze):
    """Count connected regions formed by path cells (value 0)."""
    path = maze == 0
    rows, cols = path.shape
    seen = np.zeros(path.shape, dtype=bool)
    count = 0
    for r, c in zip(*np.nonzero(path)):
        r, c = int(r), int(c)
        if seen[r, c]:
            continue
        count += 1
        seen[r, c] = True
        stack = [(r, c)]
        while stack:
            cr, cc = stack.pop()
            for dr, dc in DIRECTIONS:
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < rows and 0 <= nc < cols and path[nr, nc] and not seen[nr, nc]:
                    seen[nr, nc] = True
                    stack.append((nr, nc))
    return count


class MazeGenerator:
    """Generates mazes with DFS or Prim and post-processes them by removing walls."""

    ALGORITHMS = ("dfs", "prim")

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols).
            start_point: optional [row, col] start; defaults are [0, 0] (DFS) and [1, 1] (Prim).
            seed: optional random seed.

        Returns:
            dict with success, error, maze_matrix, start_point, end_point,
            generation_time (seconds) and algorithm. On failure maze_matrix is None
            and error describes the problem.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        try:
            if name is None:
                raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
            if name not in self.ALGORITHMS:
                raise ValueError(f"unsupported generation algorithm '{algorithm}'; choose from dfs, prim")
            if name == "dfs":
                raw = generate_dfs_maze(size, start_point, seed)
            else:
                raw = generate_prim_maze(size, start_point, seed)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "maze_matrix": None,
                "start_point": None,
                "end_point": None,
                "generation_time": 0.0,
                "algorithm": name,
            }

        return {
            "success": True,
            "error": None,
            "maze_matrix": raw["maze_matrix"],
            "start_point": raw["start_point"],
            "end_point": raw["end_point"],
            "generation_time": raw["generation_time"],
            "algorithm": name,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove walls that lie between two adjacent path cells.

        Following the PRD convention for this operation, walls are 1 and path
        cells are 0; each removed wall changes from 1 to 0. The number of removed
        walls equals wall_count, or the number of available candidates if smaller.
        Connectivity is verified: if the number of path regions would increase,
        the original maze is returned unchanged.

        Args:
            maze_matrix: 2-D numeric maze.
            wall_count: non-negative integer number of walls to remove.
            seed: optional random seed.

        Returns:
            numpy.ndarray with the same shape and dtype as the input.

        Raises:
            TypeError / ValueError with a descriptive message for invalid input.
        """
        maze = as_maze_array(maze_matrix)
        if not is_integer(wall_count):
            raise TypeError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        original = maze.copy()
        candidates = _find_removable_walls(original)
        count = min(int(wall_count), len(candidates))
        rng = random.Random(seed)
        chosen = rng.sample(candidates, count) if count > 0 else []

        result = original.copy()
        for r, c in chosen:
            result[r, c] = 0

        if _count_path_components(result) > _count_path_components(original):
            return original  # verification failed: keep connectivity unchanged
        return result
