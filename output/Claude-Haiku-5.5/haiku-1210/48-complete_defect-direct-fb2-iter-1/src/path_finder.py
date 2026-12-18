"""Path finding facade dispatching to the DFS, BFS, and A* solvers."""

from typing import Any, Dict

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from maze_validator import MazeValidator


class PathFinder:
    """Runs a named search algorithm on a maze and reports the result."""

    ALGORITHMS = ("dfs", "bfs", "astar")
    _SOLVERS = {
        "dfs": solve_dfs,
        "bfs": solve_bfs,
        "astar": solve_astar,
    }

    def __init__(self) -> None:
        self._validator = MazeValidator()

    def solve(self, algorithm: Any, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs", or "astar".
            maze_matrix: 2D matrix with 0 for open cells and 1 for walls.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int steps), search_time (float),
            algorithm (str), and error (str or None).
        """
        result: Dict[str, Any] = {
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": None,
        }
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self._SOLVERS:
            result["error"] = (
                f"unsupported algorithm {algorithm!r}; choose one of {list(self.ALGORITHMS)}"
            )
            return result
        result["algorithm"] = name

        if start_point is None or end_point is None:
            result["error"] = "start_point and end_point are required"
            return result

        report = self._validator.validate(maze_matrix, start_point, end_point)
        if not report["valid"]:
            result["error"] = "invalid input: " + report["error_message"]
            return result

        maze = np.asarray(maze_matrix).astype(np.uint8)
        try:
            solver_result = self._SOLVERS[name](maze, report["start_point"], report["end_point"])
        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)
            return result
        result.update(solver_result)
        result["algorithm"] = name
        result["error"] = None
        return result
