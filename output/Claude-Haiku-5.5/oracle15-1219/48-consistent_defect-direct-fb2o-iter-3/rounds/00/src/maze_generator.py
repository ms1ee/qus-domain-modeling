"""Maze generation facade: DFS/Prim generation, start/end setup and wall removal."""

import heapq
import random
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import bfs_distances, check_maze_matrix, iter_neighbors, normalize_size, to_point
from algorithms.dfs_generator import DFSGenerator
from algorithms.prim_generator import PrimGenerator
from config import DFS_DEFAULT_START, PATH_VALUE, PRIM_DEFAULT_START, SUPPORTED_GENERATORS, WALL_VALUE


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them."""

    def __init__(self, seed: Optional[int] = None):
        self._rng = random.Random(seed)
        self._generators = {"dfs": DFSGenerator(), "prim": PrimGenerator()}

    def generate(self, algorithm, size, start_point=None, seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Returns a dict with keys: success, error, maze_matrix, start_point,
        end_point, generation_time, algorithm, shape.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "maze_matrix": None,
            "start_point": None,
            "end_point": None,
            "generation_time": 0.0,
            "algorithm": algorithm,
            "shape": None,
        }
        try:
            if not isinstance(algorithm, str) or algorithm.lower() not in SUPPORTED_GENERATORS:
                raise ValueError(
                    f"unsupported generation algorithm {algorithm!r}; "
                    f"expected one of {SUPPORTED_GENERATORS}"
                )
            algo = algorithm.lower()
            rows, cols = normalize_size(size)

            if start_point is None:
                start = DFS_DEFAULT_START if algo == "dfs" else PRIM_DEFAULT_START
            else:
                start = to_point(start_point, "start_point")
            if not (0 <= start[0] < rows and 0 <= start[1] < cols):
                raise ValueError(f"start_point {list(start)} is out of bounds for size {rows}x{cols}")

            rng = random.Random(seed) if seed is not None else self._rng
            raw = self._generators[algo].generate((rows, cols), rng)
            maze = raw["maze_matrix"]

            self._ensure_start_open(maze, start)
            end = self._farthest_point(maze, start)

            result.update(
                success=True,
                maze_matrix=maze,
                start_point=[start[0], start[1]],
                end_point=[end[0], end[1]],
                generation_time=raw["generation_time"],
                algorithm=algo,
                shape=maze.shape,
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def remove_walls(self, maze_matrix, wall_count) -> np.ndarray:
        """Remove up to wall_count walls that lie between two adjacent path cells.

        Removing walls only opens passages, so connectivity can never be lost;
        the component count is verified before and after anyway.
        Raises TypeError/ValueError for invalid arguments.
        """
        maze = check_maze_matrix(maze_matrix)
        if isinstance(wall_count, (bool, np.bool_)) or not isinstance(wall_count, (int, np.integer)):
            raise TypeError("wall_count must be an integer")
        if wall_count < 0:
            raise ValueError("wall_count must not be negative")

        result = np.array(maze, copy=True)
        rows, cols = result.shape
        candidates = []
        for r in range(1, rows - 1):
            for c in range(1, cols - 1):
                if result[r, c] != WALL_VALUE:
                    continue
                vertical = result[r - 1, c] == PATH_VALUE and result[r + 1, c] == PATH_VALUE
                horizontal = result[r, c - 1] == PATH_VALUE and result[r, c + 1] == PATH_VALUE
                if vertical or horizontal:
                    candidates.append((r, c))

        before = self._count_components(maze)
        k = min(int(wall_count), len(candidates))
        for r, c in self._rng.sample(candidates, k):
            result[r, c] = PATH_VALUE
        after = self._count_components(result)
        if after > before:
            raise RuntimeError("wall removal unexpectedly broke maze connectivity")
        return result

    @staticmethod
    def _count_components(maze: np.ndarray) -> int:
        rows, cols = maze.shape
        seen = np.zeros(maze.shape, dtype=bool)
        count = 0
        for r in range(rows):
            for c in range(cols):
                if maze[r, c] == PATH_VALUE and not seen[r, c]:
                    count += 1
                    for node in bfs_distances(maze, (r, c)):
                        seen[node] = True
        return count

    @staticmethod
    def _ensure_start_open(maze: np.ndarray, start) -> None:
        """Open the start cell; if it was a wall, connect it to the nearest path cell."""
        if maze[start] == PATH_VALUE:
            return
        shape = maze.shape
        dist = {start: 0}
        parent = {start: None}
        heap = [(0, start)]
        target = None
        while heap:
            cost, node = heapq.heappop(heap)
            if cost > dist[node]:
                continue
            if node != start and maze[node] == PATH_VALUE:
                target = node
                break
            for nb in iter_neighbors(node, shape):
                new_cost = cost + (1 if maze[nb] == WALL_VALUE else 0)
                if nb not in dist or new_cost < dist[nb]:
                    dist[nb] = new_cost
                    parent[nb] = node
                    heapq.heappush(heap, (new_cost, nb))
        maze[start] = PATH_VALUE
        if target is None:
            return
        node = parent[target]
        while node is not None and node != start:
            maze[node] = PATH_VALUE
            node = parent[node]

    @staticmethod
    def _farthest_point(maze: np.ndarray, start):
        dist = bfs_distances(maze, start)
        far, best = start, -1
        for node, d in dist.items():
            if d > best:
                far, best = node, d
        return far
