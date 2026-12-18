"""Maze generation facade and wall-removal post-processing."""

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

import config
from algorithms import dfs_generator, prim_generator
from algorithms.common import (bfs_distances, count_open_components, parse_point,
                               validate_maze_array)


def parse_size(size: Any) -> Tuple[int, int]:
    """Parse ``size`` as an int (square maze) or a (rows, cols) pair of cell counts.

    The output matrix has shape (2*rows+1, 2*cols+1).
    """
    if isinstance(size, bool):
        raise ValueError("size must be a positive integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        values = list(size)
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise ValueError("size values must be integers")
        rows, cols = int(values[0]), int(values[1])
    else:
        raise ValueError("size must be a positive integer or a (rows, cols) pair")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {(rows, cols)}")
    if rows * cols > config.MAX_MAZE_CELLS:
        raise ValueError(f"maze size {(rows, cols)} exceeds the limit of "
                         f"{config.MAX_MAZE_CELLS} cells")
    return rows, cols


def resolve_start_cell(start_point: Any, rows: int, cols: int) -> Tuple[int, int]:
    """Map a matrix-coordinate start point onto the generator's cell grid.

    The point must lie inside the output matrix; it is snapped to the cell
    containing it. ``None`` means the default [0, 0].
    """
    if start_point is None:
        start_point = list(config.DEFAULT_START_POINT)
    shape = (2 * rows + 1, 2 * cols + 1)
    r, c = parse_point(start_point, shape, "start_point")
    return min(r // 2, rows - 1), min(c // 2, cols - 1)


def find_farthest_point(maze: np.ndarray, start: List[int]) -> List[int]:
    """Return the reachable open cell with the greatest BFS distance from ``start``."""
    distances = bfs_distances(maze, (int(start[0]), int(start[1])))
    best = (int(start[0]), int(start[1]))
    best_dist = -1
    for node, dist in distances.items():
        if dist > best_dist:
            best, best_dist = node, dist
    return [best[0], best[1]]


def removable_wall_candidates(grid: np.ndarray) -> List[Tuple[int, int]]:
    """Interior wall cells lying between two open cells (removal keeps connectivity)."""
    inner = grid[1:-1, 1:-1] == 1
    vertical = (grid[:-2, 1:-1] == 0) & (grid[2:, 1:-1] == 0)
    horizontal = (grid[1:-1, :-2] == 0) & (grid[1:-1, 2:] == 0)
    mask = inner & (vertical | horizontal)
    rows, cols = np.nonzero(mask)
    return [(int(r) + 1, int(c) + 1) for r, c in zip(rows, cols)]


class MazeGenerator:
    """Generate mazes with DFS or PRIM and post-process them by removing walls."""

    GENERATORS = {
        "dfs": dfs_generator.generate_maze,
        "prim": prim_generator.generate_maze,
    }

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)

    def generate(self, algorithm: str, size: Any, start_point: Any = None,
                 seed: Optional[int] = None) -> Dict[str, Any]:
        """Generate a maze.

        Args:
            algorithm: "dfs" or "prim".
            size: int (square) or (rows, cols) number of cells; matrix is (2r+1, 2c+1).
            start_point: [row, col] in matrix coordinates, default [0, 0].
            seed: optional seed for reproducible output.

        Returns a dict with: success, algorithm, maze_matrix (uint8, 0=path, 1=wall),
        start_point, end_point ([row, col] lists), generation_time (seconds), error.
        """
        result: Dict[str, Any] = {
            "success": False, "algorithm": None, "maze_matrix": None,
            "start_point": None, "end_point": None, "generation_time": 0.0, "error": None,
        }
        try:
            if not isinstance(algorithm, str):
                raise ValueError("algorithm must be a string: 'dfs' or 'prim'")
            name = algorithm.strip().lower()
            if name not in config.SUPPORTED_GENERATORS:
                raise ValueError(f"unsupported generator '{algorithm}'; supported: dfs, prim")
            result["algorithm"] = name
            rows, cols = parse_size(size)
            start_cell = resolve_start_cell(start_point, rows, cols)
            gen_seed = seed if seed is not None else self._rng.getrandbits(32)

            t0 = time.perf_counter()
            maze, _ = self.GENERATORS[name](rows, cols, start_cell, seed=gen_seed)
            elapsed = time.perf_counter() - t0

            start_matrix = [2 * start_cell[0] + 1, 2 * start_cell[1] + 1]
            end_matrix = find_farthest_point(maze, start_matrix)
            result.update(success=True, maze_matrix=maze, start_point=start_matrix,
                          end_point=end_matrix, generation_time=float(elapsed))
        except ValueError as exc:
            result["error"] = str(exc)
        except Exception as exc:
            result["error"] = f"unexpected generation failure: {exc}"
        return result

    def remove_walls(self, maze_matrix: Any, wall_count: int) -> np.ndarray:
        """Randomly remove up to ``wall_count`` interior walls and return the new matrix.

        Only walls sitting between two open cells are removed, so connectivity is
        preserved and verified after removal.

        Raises ValueError for invalid input or if no wall could be removed.
        """
        return self.remove_walls_detailed(maze_matrix, wall_count)["maze_matrix"]

    def remove_walls_detailed(self, maze_matrix: Any, wall_count: int) -> Dict[str, Any]:
        """Same as remove_walls but returns a report dict with removal statistics."""
        grid = validate_maze_array(maze_matrix)
        if isinstance(wall_count, bool) or not isinstance(wall_count, (int, np.integer)):
            raise ValueError("wall_count must be a non-negative integer")
        if wall_count < 0:
            raise ValueError(f"wall_count must be non-negative, got {wall_count}")
        wall_count = int(wall_count)

        components_before = count_open_components(grid)
        candidates = removable_wall_candidates(grid)
        self._rng.shuffle(candidates)
        chosen = candidates[:wall_count]

        new_grid = grid.copy()
        for r, c in chosen:
            new_grid[r, c] = 0

        components_after = count_open_components(new_grid)
        if components_after > components_before:
            raise ValueError("wall removal would disconnect the maze; operation aborted")
        removed = int(np.count_nonzero(grid == 1) - np.count_nonzero(new_grid == 1))
        if wall_count > 0 and removed == 0:
            raise ValueError("no walls could be removed without breaking maze structure")
        return {
            "maze_matrix": new_grid,
            "requested": wall_count,
            "walls_removed": removed,
            "connectivity_preserved": components_after <= components_before,
        }
