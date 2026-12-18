"""High-level maze generation and wall-removal interface."""

import random

import numpy as np

from config import PATH_VALUE, WALL_VALUE
from algorithms._common import normalize_name, normalize_size, open_grid
from algorithms.dfs_generator import DFSMazeGenerator
from algorithms.prim_generator import PrimMazeGenerator
from maze_validator import MazeValidator

GENERATORS = {"dfs": DFSMazeGenerator, "prim": PrimMazeGenerator}


def _count_components(maze):
    """Count connected components of path cells."""
    grid = open_grid(maze)
    rows, cols = len(grid), len(grid[0])
    seen = [[False] * cols for _ in range(rows)]
    components = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] and not seen[r][c]:
                components += 1
                stack = [(r, c)]
                seen[r][c] = True
                while stack:
                    cr, cc = stack.pop()
                    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        nr, nc = cr + dr, cc + dc
                        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] and not seen[nr][nc]:
                            seen[nr][nc] = True
                            stack.append((nr, nc))
    return components


class MazeGenerator:
    """Generate mazes and post-process them by removing walls."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze with "dfs" or "prim".

        Returns dict with keys: success, error, algorithm, size, maze_matrix,
        start_point, end_point, generation_time (seconds).
        """
        result = {
            "success": False,
            "error": None,
            "algorithm": None,
            "size": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }
        try:
            name = normalize_name(algorithm)
            result["algorithm"] = name
            if name not in GENERATORS:
                raise ValueError(f"unsupported generation algorithm '{algorithm}'; choose from dfs, prim")
            rows, cols = normalize_size(size)
            result["size"] = [rows, cols]
            generator = GENERATORS[name](seed=self._rng.getrandbits(32))
            out = generator.generate((rows, cols), start_point)
            result.update(
                success=True,
                maze_matrix=out["maze_matrix"],
                start_point=out["start_point"],
                end_point=out["end_point"],
                generation_time=out["generation_time"],
            )
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"maze generation failed: {exc}"
        return result

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Remove randomly chosen walls that lie between two adjacent path cells.

        The number of removed walls equals wall_count, or the number of
        candidate walls if that is smaller. Connectivity is verified afterwards.
        Raises ValueError for invalid input.
        """
        validation = MazeValidator().validate(maze_matrix)
        if not validation["valid"]:
            raise ValueError(f"invalid maze matrix: {validation['error_message']}")
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must be non-negative")

        maze = np.asarray(maze_matrix)
        rows, cols = maze.shape
        candidates = []
        for r in range(rows):
            for c in range(cols):
                if maze[r, c] != WALL_VALUE:
                    continue
                vertical = 0 < r < rows - 1 and maze[r - 1, c] == PATH_VALUE and maze[r + 1, c] == PATH_VALUE
                horizontal = 0 < c < cols - 1 and maze[r, c - 1] == PATH_VALUE and maze[r, c + 1] == PATH_VALUE
                if vertical or horizontal:
                    candidates.append((r, c))

        rng = random.Random(seed) if seed is not None else self._rng
        count = min(int(wall_count), len(candidates))
        chosen = rng.sample(candidates, count)

        result = maze.copy()
        for r, c in chosen:
            result[r, c] = PATH_VALUE

        before = _count_components(maze)
        after = _count_components(result)
        if after > before:
            raise RuntimeError("wall removal broke maze connectivity")
        return result
