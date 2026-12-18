"""Maze generation facade plus post-processing (wall removal)."""

import random
import time
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    count_components,
    check_maze_array,
    end_node,
    snap_to_node,
    validate_point,
    validate_size,
)
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator

GENERATORS = {"dfs": DFSGenerator, "prim": PrimGenerator}


class MazeGenerator:
    """Generates mazes with DFS or Prim and removes walls for post-processing."""

    def __init__(self, seed: Optional[int] = None, config: Any = None) -> None:
        self.rng = random.Random(seed)
        self.config = config
        self.last_error: Optional[str] = None
        self.last_removed: int = 0

    def generate(self, algorithm: str, size: Any, start_point: Any = None) -> Dict[str, Any]:
        """Generate a maze.

        Returns a dict with keys: success, algorithm, maze_matrix, start_point,
        end_point, generation_time, is_connected, error.
        """
        result: Dict[str, Any] = {
            "success": False,
            "algorithm": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "is_connected": False,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str):
                raise TypeError("algorithm must be a string ('dfs' or 'prim')")
            name = algorithm.lower()
            if name not in GENERATORS:
                raise ValueError(f"unsupported generation algorithm {algorithm!r}; use 'dfs' or 'prim'")
            rows, cols = validate_size(size)
            if start_point is None:
                if self.config is not None:
                    start_point = self.config.get("default_start_point", [0, 0])
                else:
                    start_point = [0, 0]
            sr, sc = validate_point(start_point, rows, cols, "start_point")
            snapped = snap_to_node(sr, sc)

            generator = GENERATORS[name](rows, cols, rng=self.rng)
            began = time.perf_counter()
            maze = generator.generate(snapped)
            elapsed = time.perf_counter() - began

            end = end_node(rows, cols)
            result.update(
                {
                    "success": True,
                    "algorithm": name,
                    "maze_matrix": maze,
                    "start_point": [int(snapped[0]), int(snapped[1])],
                    "end_point": [int(end[0]), int(end[1])],
                    "generation_time": float(elapsed),
                    "is_connected": count_components(maze) == 1,
                }
            )
            self.last_error = None
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            self.last_error = str(exc)
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: Any) -> np.ndarray:
        """Remove up to `wall_count` interior walls at random.

        Walls adjacent to at least two path cells are preferred to create loops.
        Connectivity is verified after removal; if it were to degrade, the
        original maze is returned unchanged and last_error is set.
        """
        self.last_error = None
        self.last_removed = 0
        if not isinstance(maze_matrix, np.ndarray):
            self.last_error = "maze_matrix must be a numpy.ndarray"
            return np.empty((0, 0), dtype=np.uint8)
        original = maze_matrix.copy()
        message = check_maze_array(maze_matrix)
        if message is not None:
            self.last_error = message
            return original
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)) or wall_count < 0:
            self.last_error = "wall_count must be a non-negative integer"
            return original

        m = np.asarray(maze_matrix).astype(np.uint8)
        rows, cols = m.shape
        strong, weak = [], []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if m[r, c] == 1:
                    open_neighbors = sum(1 for dr, dc in DIRECTIONS if m[r + dr, c + dc] == 0)
                    if open_neighbors >= 2:
                        strong.append((r, c))
                    elif open_neighbors == 1:
                        weak.append((r, c))

        self.rng.shuffle(strong)
        self.rng.shuffle(weak)
        chosen = (strong + weak)[: int(wall_count)]

        updated = m.copy()
        for r, c in chosen:
            updated[r, c] = 0

        before = count_components(m)
        after = count_components(updated)
        if after > before:
            self.last_error = "wall removal would break connectivity; original maze returned"
            return original

        self.last_removed = len(chosen)
        return updated
