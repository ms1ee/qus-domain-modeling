"""Pathfinding facade that dispatches to the DFS, BFS and A* solvers."""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional

import numpy as np

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import PathResult
from config import ALGORITHM_ALIASES, SOLVER_ALGORITHMS


def normalize_solver_name(algorithm: Any) -> str:
    """Return the canonical solver name ("dfs", "bfs", "astar").

    Raises:
        ValueError: If the name is not supported.
    """
    if not isinstance(algorithm, str):
        raise ValueError(
            f"algorithm must be a string, got {type(algorithm).__name__}"
        )
    key = algorithm.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    if key not in SOLVER_ALGORITHMS:
        raise ValueError(
            f"unsupported pathfinding algorithm {algorithm!r}; "
            f"expected one of {list(SOLVER_ALGORITHMS)}"
        )
    return key


class PathFinder:
    """Run a named pathfinding algorithm and report a dictionary of results."""

    SOLVERS: Dict[str, Callable[..., PathResult]] = {
        "dfs": dfs_solver.solve,
        "bfs": bfs_solver.solve,
        "astar": astar_solver.solve,
    }

    def __init__(self) -> None:
        self.algorithm_name: Optional[str] = None
        self.maze_matrix: Optional[np.ndarray] = None
        self.start_point = None
        self.end_point = None
        self.visited_matrix: Optional[np.ndarray] = None

    def solve(self, algorithm: str, maze_matrix, start_point, end_point) -> dict:
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: uint8 maze (0 path, 1 wall).
            start_point: [row, col] start.
            end_point: [row, col] end.

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str), error (str or None), success (bool).
        """
        output: Dict[str, Any] = {
            "success": False,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": None,
        }
        try:
            key = normalize_solver_name(algorithm)
            result = self.SOLVERS[key](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            output["error"] = str(exc)
            return output

        self.algorithm_name = key
        self.maze_matrix = maze_matrix
        self.start_point = list(result_start(start_point))
        self.end_point = list(result_start(end_point))
        self.visited_matrix = result.visited

        output.update(
            success=True,
            found_solution=bool(result.found),
            path=result.path,
            explored_nodes_count=int(result.nodes_explored),
            path_length=int(result.path_length),
            search_time=float(result.search_time),
            algorithm=key,
        )
        return output


def result_start(point):
    """Return a copy of a [row, col] point as a list of ints (best effort)."""
    try:
        return [int(point[0]), int(point[1])]
    except (TypeError, ValueError, IndexError):
        return []
