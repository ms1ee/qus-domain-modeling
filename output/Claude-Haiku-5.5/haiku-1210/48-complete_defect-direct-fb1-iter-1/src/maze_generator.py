"""Maze generation facade with optional wall removal post-processing."""

import random
import time

import numpy as np

from algorithms.common import check_maze_matrix, normalize_algorithm_name, parse_point, parse_size
from algorithms.dfs_generator import generate_dfs
from algorithms.prim_generator import generate_prim
from maze_validator import is_connected

GENERATORS = {"dfs": generate_dfs, "prim": generate_prim}


def _connect_start(maze, start):
    """Open the requested start cell and connect it to the cell lattice.

    Cells of the generated maze sit at even coordinates. If the requested
    start is off the lattice, an L-shaped corridor is carved from it to the
    nearest lattice cell at or above/left of it. Carving only opens cells,
    so the maze stays connected.
    """
    sr, sc = start
    tr, tc = sr - sr % 2, sc - sc % 2
    if (tr, tc) == (sr, sc):
        return
    for r in range(min(sr, tr), max(sr, tr) + 1):
        maze[r, sc] = 0
    for c in range(min(sc, tc), max(sc, tc) + 1):
        maze[tr, c] = 0


class MazeGenerator:
    """Generates mazes with DFS or PRIM and removes walls on request.

    Maze convention: uint8 matrix, 1 = wall, 0 = open. Cells sit at even
    [row, col] coordinates; the start point defaults to [0, 0] and the end
    point is the bottom-right cell.
    """

    def __init__(self):
        self.last_removal_report = None

    @staticmethod
    def _error(algorithm, message):
        return {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": message,
        }

    def generate(self, algorithm, size, start_point=None, seed=None):
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int or (rows, cols); must be positive.
            start_point: [row, col] start; defaults to [0, 0]. The returned
                start_point is exactly the requested coordinate and is open.
            seed: optional random seed for reproducible mazes.

        Returns a dict with keys success, maze_matrix, start_point,
        end_point, generation_time, error (and algorithm).
        """
        name = normalize_algorithm_name(algorithm)
        if name not in GENERATORS:
            return self._error(
                algorithm,
                f"unsupported generation algorithm {algorithm!r}; choose from {sorted(GENERATORS)}",
            )

        shape, error = parse_size(size)
        if error is not None:
            return self._error(name, error)
        rows, cols = shape

        if start_point is None:
            start_point = [0, 0]
        start, error = parse_point(start_point, shape, "start_point")
        if error is not None:
            return self._error(name, error)
        lattice_start = (start[0] - start[0] % 2, start[1] - start[1] % 2)

        began = time.perf_counter()
        try:
            maze, _ = GENERATORS[name](rows, cols, lattice_start, random.Random(seed))
            maze = np.asarray(maze, dtype=np.uint8)
            _connect_start(maze, start)
        except Exception as exc:  # pragma: no cover - defensive
            return self._error(name, f"maze generation failed: {exc}")
        elapsed = time.perf_counter() - began

        end = (2 * ((rows - 1) // 2), 2 * ((cols - 1) // 2))
        return {
            "success": True,
            "algorithm": name,
            "maze_matrix": maze,
            "start_point": [int(start[0]), int(start[1])],
            "end_point": [int(end[0]), int(end[1])],
            "generation_time": float(elapsed),
            "size": [rows, cols],
            "error": None,
        }

    def remove_walls(self, maze_matrix, wall_count, seed=None):
        """Randomly remove up to ``wall_count`` interior walls.

        Only walls that separate two open cells are candidates, so removal
        creates loops without isolating cells. Connectivity is verified after
        removal; the outcome is stored in ``self.last_removal_report``.

        Returns a new uint8 maze matrix. Raises ValueError on invalid input.
        """
        error = check_maze_matrix(maze_matrix)
        if error is not None:
            raise ValueError(error)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(
            wall_count, (int, np.integer)
        ):
            raise ValueError(f"wall_count must be an integer, got {type(wall_count).__name__}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")

        maze = np.array(maze_matrix, dtype=np.uint8, copy=True)
        rows, cols = maze.shape
        walls_before = int(np.count_nonzero(maze == 1))

        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if maze[r, c] != 1:
                    continue
                vertical = maze[r - 1, c] == 0 and maze[r + 1, c] == 0
                horizontal = maze[r, c - 1] == 0 and maze[r, c + 1] == 0
                if vertical or horizontal:
                    candidates.append((r, c))

        rng = random.Random(seed)
        rng.shuffle(candidates)
        removed = 0
        for r, c in candidates:
            if removed >= wall_count:
                break
            maze[r, c] = 0
            removed += 1

        walls_after = int(np.count_nonzero(maze == 1))
        if walls_before - walls_after != removed:
            raise RuntimeError("wall removal bookkeeping mismatch")

        self.last_removal_report = {
            "requested": int(wall_count),
            "removed": removed,
            "walls_before": walls_before,
            "walls_after": walls_after,
            "walls_removed": removed > 0 or wall_count == 0,
            "connected": bool(is_connected(maze)),
        }
        return maze
