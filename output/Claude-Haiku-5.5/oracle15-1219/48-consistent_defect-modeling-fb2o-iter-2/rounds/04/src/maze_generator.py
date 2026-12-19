"""Maze generation facade and wall-removal post-processing."""

import random

import numpy as np

from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from maze_common import (
    PATH_VALUE,
    WALL_VALUE,
    count_open_components,
    validate_maze_array,
)


def _failure(message, algorithm=None):
    return {
        "success": False,
        "error": message,
        "algorithm": algorithm,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
    }


class MazeGenerator:
    """Entry point for generating mazes and post-processing them."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self._generators = {
            "dfs": DFSGenerator(self._rng),
            "prim": PrimGenerator(self._rng),
        }

    def generate(self, algorithm, size, start_point=None):
        """Generate a maze with "dfs" or "prim".

        Returns a dict with keys maze_matrix, start_point, end_point,
        generation_time, success and error. Invalid input yields success=False
        with a descriptive error instead of raising.
        """
        key = str(algorithm).strip().lower() if algorithm is not None else ""
        if key not in self._generators:
            return _failure(
                f"unsupported generation algorithm {algorithm!r}; choose 'dfs' or 'prim'",
                algorithm,
            )
        try:
            result = self._generators[key].generate(size, start_point)
        except (TypeError, ValueError) as exc:
            return _failure(str(exc), key)
        result["algorithm"] = key
        result["success"] = True
        result["error"] = ""
        return result

    def remove_walls(self, maze_matrix, wall_count):
        """Remove about ``wall_count`` walls (0 -> 1), preferring walls that lie
        between two path cells. If there are not enough such walls, walls next
        to a path cell are removed as well. Removing walls only opens passages
        next to existing paths, so connectivity is preserved; the number of
        open components is verified before and after.
        Raises TypeError/ValueError for invalid inputs.
        """
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError(f"wall_count must be an integer, got {wall_count!r}")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        original = np.asarray(maze_matrix)
        arr = validate_maze_array(maze_matrix)
        height, width = arr.shape
        before = count_open_components(arr)

        primary = []
        secondary = []
        for r in range(height):
            for c in range(width):
                if arr[r, c] != WALL_VALUE:
                    continue
                horizontal = (
                    0 < c < width - 1
                    and arr[r, c - 1] == PATH_VALUE
                    and arr[r, c + 1] == PATH_VALUE
                )
                vertical = (
                    0 < r < height - 1
                    and arr[r - 1, c] == PATH_VALUE
                    and arr[r + 1, c] == PATH_VALUE
                )
                if horizontal or vertical:
                    primary.append((r, c))
                else:
                    touches = any(
                        0 <= r + dr < height and 0 <= c + dc < width
                        and arr[r + dr, c + dc] == PATH_VALUE
                        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                    )
                    if touches:
                        secondary.append((r, c))

        target = int(wall_count)
        chosen = self._rng.sample(primary, min(target, len(primary)))
        remaining = target - len(chosen)
        if remaining > 0 and secondary:
            chosen += self._rng.sample(secondary, min(remaining, len(secondary)))

        result = arr.copy()
        for r, c in chosen:
            result[r, c] = PATH_VALUE

        after = count_open_components(result)
        if after > before:
            raise RuntimeError("wall removal unexpectedly disconnected the maze")

        out_dtype = original.dtype if original.dtype.kind in ("i", "u", "b") else np.uint8
        return result.astype(out_dtype)
