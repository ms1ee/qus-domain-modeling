"""Maze generation facade and wall-removal post-processing."""

from __future__ import annotations

from collections import deque
from time import perf_counter
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.base import coerce_maze, iter_open_neighbors, normalize_point
from algorithms.dfs_generator import DFSMazeGenerator
from algorithms.prim_generator import PrimMazeGenerator
from config import Config

MIN_SIZE = 3
SUPPORTED_ALGORITHMS = ("dfs", "prim")


def normalize_size(size: Any) -> Tuple[Optional[Tuple[int, int]], Optional[str]]:
    """Validate a maze size (int or (rows, cols)).

    Returns ((rows, cols), None) or (None, error_message).
    """
    if isinstance(size, (int, np.integer)) and not isinstance(size, bool):
        items: List[Any] = [size, size]
    else:
        try:
            items = list(size)
        except TypeError:
            return None, "size must be an integer or a (rows, columns) pair"
    if len(items) != 2:
        return None, "size must contain exactly two dimensions (rows, columns)"
    dims: List[int] = []
    for item in items:
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            return None, f"size dimensions must be integers, got {item!r}"
        dims.append(int(item))
    if any(d < 0 for d in dims):
        return None, f"negative maze size is not allowed: {tuple(dims)}"
    if any(d < MIN_SIZE for d in dims):
        return None, f"maze size must be at least {MIN_SIZE} in each dimension, got {tuple(dims)}"
    return (dims[0], dims[1]), None


def _removable_walls(arr: np.ndarray) -> List[Tuple[int, int]]:
    """Return walls whose two opposite neighbours are both open paths."""
    mask = np.zeros(arr.shape, dtype=bool)
    if arr.shape[0] >= 3:
        mask[1:-1, :] |= (arr[1:-1, :] == 1) & (arr[:-2, :] == 0) & (arr[2:, :] == 0)
    if arr.shape[1] >= 3:
        mask[:, 1:-1] |= (arr[:, 1:-1] == 1) & (arr[:, :-2] == 0) & (arr[:, 2:] == 0)
    return [(int(r), int(c)) for r, c in np.argwhere(mask)]


def _count_path_components(arr: np.ndarray) -> int:
    """Count connected components of open cells."""
    passable = (arr == 0).tolist()
    seen = np.zeros(arr.shape, dtype=bool)
    components = 0
    for r in range(arr.shape[0]):
        for c in range(arr.shape[1]):
            if passable[r][c] and not seen[r, c]:
                components += 1
                seen[r, c] = True
                queue: deque = deque([(r, c)])
                while queue:
                    node = queue.popleft()
                    for nb in iter_open_neighbors(passable, node):
                        if not seen[nb[0], nb[1]]:
                            seen[nb[0], nb[1]] = True
                            queue.append(nb)
    return components


class MazeGenerator:
    """Public maze generation API supporting DFS and Prim algorithms."""

    def __init__(self, config: Optional[Config] = None, seed: Optional[int] = None) -> None:
        self.config: Config = config if config is not None else Config()
        self._rng: np.random.Generator = np.random.default_rng(seed)
        self.last_stats: Dict[str, Any] = {}
        self.last_wall_count: int = 0
        self.last_removed_count: int = 0
        self.last_error: Optional[str] = None

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
        }

    def generate(
        self,
        algorithm: str,
        size: Any,
        start_point: Any = None,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate a maze with 'dfs' or 'prim'.

        Returns a dict with keys maze_matrix, start_point, end_point,
        generation_time, success and error.
        """
        try:
            return self._generate(algorithm, size, start_point, seed)
        except Exception as exc:  # noqa: BLE001 - keep API non-crashing
            return self._error(f"maze generation failed: {exc}")

    def _generate(
        self, algorithm: Any, size: Any, start_point: Any, seed: Optional[int]
    ) -> Dict[str, Any]:
        if not isinstance(algorithm, str):
            return self._error("algorithm must be a string: 'dfs' or 'prim'")
        name = algorithm.strip().lower()
        if name not in SUPPORTED_ALGORITHMS:
            return self._error(f"unsupported algorithm '{algorithm}'; choose 'dfs' or 'prim'")

        dims, err = normalize_size(size)
        if err:
            return self._error(err)

        default_start = (
            self.config.default_start_dfs if name == "dfs" else self.config.default_start_prim
        )
        raw_start = default_start if start_point is None else start_point
        start, err = normalize_point(raw_start, dims, "start_point")
        if err:
            return self._error(err)

        rng = np.random.default_rng(seed) if seed is not None else self._rng
        t0 = perf_counter()
        if name == "dfs":
            maze, start_used, end = DFSMazeGenerator(rng).generate(dims, start)
        else:
            maze, start_used, end = PrimMazeGenerator(rng).generate(dims, start)
        elapsed = float(perf_counter() - t0)

        self.last_stats = {"algorithm": name, "generation_time": elapsed}
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "size": dims,
            "maze_matrix": maze,
            "start_point": start_used,
            "end_point": end,
            "generation_time": elapsed,
        }

    def remove_walls(self, maze_matrix: Any, wall_count: int) -> np.ndarray:
        """Randomly remove walls that lie between two adjacent open cells.

        Removing such walls only adds passages, so connectivity is preserved;
        the number of components is verified before and after removal.

        On invalid input, returns an empty uint8 array (shape (0, 0)) and sets
        self.last_error to a descriptive message instead of raising.
        """
        self.last_error = None
        try:
            arr, err = coerce_maze(maze_matrix)
            if err:
                raise ValueError(err)
            if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
                raise TypeError("wall_count must be an integer")
            if wall_count < 0:
                raise ValueError("wall_count must not be negative")

            work = arr.astype(np.uint8, copy=True)
            components_before = _count_path_components(work)
            candidates = _removable_walls(work)
            self.last_wall_count = int(wall_count)

            order = self._rng.permutation(len(candidates))
            chosen = [candidates[int(i)] for i in order[: int(wall_count)]]
            for r, c in chosen:
                work[r, c] = 0
            self.last_removed_count = len(chosen)

            components_after = _count_path_components(work)
            if components_after > components_before:
                raise RuntimeError("wall removal unexpectedly disconnected the maze")
            return work
        except (ValueError, TypeError, RuntimeError) as exc:
            self.last_error = f"wall removal failed: {exc}"
            self.last_removed_count = 0
            return np.zeros((0, 0), dtype=np.uint8)
