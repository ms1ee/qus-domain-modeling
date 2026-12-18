"""High-level maze generation API: generation with DFS/Prim and wall removal."""

import random
from typing import Any, Dict, Optional

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import PATH, SUPPORTED_GENERATORS, WALL
from utils.grid import check_matrix, find_components


class MazeGenerator:
    """Generates mazes and performs post-processing such as wall removal."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self._generators = {"dfs": DFSGenerator(), "prim": PrimGenerator()}
        self.last_removed_count = 0
        self.last_connectivity_ok: Optional[bool] = None

    def generate(self, algorithm: Any, size: Any, start_point: Any = None,
                 seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Returns a dict with keys: success, algorithm, maze_matrix, start_point,
        end_point, generation_time, statistics, error.
        """
        result: Dict[str, Any] = {
            "success": False,
            "algorithm": str(algorithm),
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": None,
            "statistics": {},
            "error": None,
        }
        try:
            key = str(algorithm).strip().lower()
            if key not in self._generators:
                raise ValueError(f"unsupported generator '{algorithm}'; choose from {list(SUPPORTED_GENERATORS)}")
            rng = random.Random(seed) if seed is not None else self._rng
            generated = self._generators[key].generate(size, start_point, rng)
            result.update(generated)
            result["algorithm"] = key
            result["success"] = True
        except (ValueError, TypeError, RuntimeError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: Any, seed: Optional[int] = None) -> np.ndarray:
        """Remove up to `wall_count` interior walls that join two open regions.

        Returns a new uint8 matrix. Walls removed are recorded in
        `last_removed_count`; connectivity is verified in `last_connectivity_ok`.
        Raises ValueError for invalid input.
        """
        error = check_matrix(maze_matrix)
        if error:
            raise ValueError(error)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        rng = random.Random(seed) if seed is not None else self._rng

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        rows, cols = maze.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] == WALL:
                    vertical = maze[r - 1, c] == PATH and maze[r + 1, c] == PATH
                    horizontal = maze[r, c - 1] == PATH and maze[r, c + 1] == PATH
                    if vertical or horizontal:
                        candidates.append((r, c))

        components_before = len(find_components(maze))
        rng.shuffle(candidates)
        removed = 0
        for r, c in candidates:
            if removed >= int(wall_count):
                break
            maze[r, c] = PATH
            removed += 1

        components_after = len(find_components(maze))
        self.last_removed_count = removed
        self.last_connectivity_ok = components_after <= components_before
        if not self.last_connectivity_ok:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")
        return maze
