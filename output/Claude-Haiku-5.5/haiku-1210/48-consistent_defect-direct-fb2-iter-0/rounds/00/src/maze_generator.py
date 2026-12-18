"""Maze generation and post-processing (wall removal)."""

import time

import numpy as np

from algorithms import dfs_generator, prim_generator
from config import DEFAULT_RANDOM_SEED, DEFAULT_START_POINTS, PATH_VALUE, SUPPORTED_GENERATORS, WALL_VALUE
from utils.grid import count_components, in_bounds, normalize_point


def _is_int(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, bool)


def remove_walls(maze_matrix, wall_count, rng=None):
    """Remove about wall_count walls that sit between two adjacent path cells.

    A wall is eligible when its two opposite neighbours (up/down or left/right)
    are both path cells. Returns a new matrix; the input is not modified.
    Raises ValueError for invalid input.
    """
    if not isinstance(maze_matrix, np.ndarray):
        raise ValueError(f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
    if maze_matrix.ndim != 2 or maze_matrix.size == 0:
        raise ValueError(f"maze_matrix must be a non-empty 2D array, got shape {maze_matrix.shape}")
    if not np.issubdtype(maze_matrix.dtype, np.integer) or not np.isin(maze_matrix, [0, 1]).all():
        raise ValueError("maze_matrix must be an integer matrix containing only 0 and 1")
    if not _is_int(wall_count) or wall_count < 0:
        raise ValueError(f"wall_count must be a non-negative integer, got {wall_count!r}")

    if rng is None:
        rng = np.random.default_rng(DEFAULT_RANDOM_SEED)

    original = maze_matrix.copy()
    rows, cols = original.shape
    if rows < 3 or cols < 3 or wall_count == 0:
        return original

    inner = original[1:-1, 1:-1]
    vertical = (original[:-2, 1:-1] == PATH_VALUE) & (original[2:, 1:-1] == PATH_VALUE)
    horizontal = (original[1:-1, :-2] == PATH_VALUE) & (original[1:-1, 2:] == PATH_VALUE)
    candidate_mask = (inner == WALL_VALUE) & (vertical | horizontal)
    candidates = np.argwhere(candidate_mask) + 1
    if len(candidates) == 0:
        return original

    count = min(wall_count, len(candidates))
    chosen = rng.choice(len(candidates), size=count, replace=False)

    result = original.copy()
    for idx in chosen:
        r_pos, c_pos = candidates[idx]
        result[r_pos, c_pos] = PATH_VALUE

    # Verification: removing walls must never split a connected region.
    before = count_components(original)
    after = count_components(result)
    if after > before:
        raise RuntimeError("wall removal broke maze connectivity")
    return result


class MazeGenerator:
    """Generates mazes with DFS or PRIM and offers wall removal."""

    SUPPORTED_ALGORITHMS = SUPPORTED_GENERATORS

    def __init__(self, seed=DEFAULT_RANDOM_SEED):
        self._rng = np.random.default_rng(seed)

    @staticmethod
    def _parse_size(size):
        if isinstance(size, (list, tuple, np.ndarray)):
            if len(size) != 2 or not all(_is_int(v) for v in size):
                raise ValueError(f"size must be an integer or a (rows, cols) pair of integers, got {size!r}")
            rows, cols = int(size[0]), int(size[1])
        elif _is_int(size):
            rows = cols = int(size)
        else:
            raise ValueError(f"size must be an integer or a (rows, cols) pair, got {size!r}")
        if rows <= 0 or cols <= 0:
            raise ValueError(f"maze size must be positive, got {size!r}")
        return rows, cols

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze.

        Returns a dict with keys: success, algorithm, maze_matrix, start_point,
        end_point, generation_time, error.
        """
        result = {
            "success": False,
            "algorithm": algorithm,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "error": None,
        }
        try:
            algo = algorithm.lower() if isinstance(algorithm, str) else None
            if algo not in SUPPORTED_GENERATORS:
                raise ValueError(f"unsupported generation algorithm {algorithm!r}; choose from {SUPPORTED_GENERATORS}")
            rows, cols = self._parse_size(size)
            if start_point is None:
                default = DEFAULT_START_POINTS[algo]
                start = (min(default[0], rows - 1), min(default[1], cols - 1))
            else:
                start = normalize_point(start_point, "start_point")
                if not in_bounds((rows, cols), start):
                    raise ValueError(f"start_point {list(start)} is out of bounds for maze size ({rows}, {cols})")
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        begin = time.perf_counter()
        if algo == "dfs":
            maze, _, end = dfs_generator.generate(rows, cols, start, self._rng)
        else:
            maze, end = prim_generator.generate(rows, cols, start, self._rng)
        elapsed = time.perf_counter() - begin

        result.update(
            success=True,
            maze_matrix=maze,
            start_point=[start[0], start[1]],
            end_point=[int(end[0]), int(end[1])],
            generation_time=float(elapsed),
        )
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Post-process a maze by removing about wall_count walls (see module-level remove_walls)."""
        return remove_walls(maze_matrix, wall_count, self._rng)
