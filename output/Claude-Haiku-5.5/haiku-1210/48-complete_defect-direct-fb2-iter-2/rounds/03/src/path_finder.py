"""Pathfinding facade used by applications and the performance module."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import normalize_algorithm
from algorithms.dfs_solver import solve_dfs
from config import SOLVING_ALGORITHMS
from maze_validator import MazeValidator


class PathFinder:
    """Dispatches pathfinding requests to DFS, BFS or A* solvers."""

    SOLVERS = {
        "dfs": solve_dfs,
        "bfs": solve_bfs,
        "astar": solve_astar,
    }

    def __init__(self):
        self.validator = MazeValidator()

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two cells.

        Args:
            algorithm: ``"dfs"``, ``"bfs"`` or ``"astar"`` (``"a*"`` also accepted).
            maze_matrix: maze with 0 for open cells and 1 for walls.
            start_point: ``[row, col]`` start coordinate.
            end_point: ``[row, col]`` end coordinate.

        Returns:
            dict with ``found_solution`` (bool), ``path`` (list of [row, col]),
            ``explored_nodes_count`` (int), ``path_length`` (number of path
            coordinates, 0 if none), ``search_time`` (seconds), ``algorithm``
            and ``error`` (None or a descriptive message).
        """
        result = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": None,
            "error": None,
        }
        try:
            key = normalize_algorithm(algorithm, SOLVING_ALGORITHMS)
            result["algorithm"] = key
            _, errors = self.validator.check_inputs(maze_matrix, start_point, end_point)
            if errors:
                raise ValueError("; ".join(errors))
            solved = self.SOLVERS[key](maze_matrix, start_point, end_point)
            result.update(solved)
        except Exception as exc:
            result["found_solution"] = False
            result["path"] = []
            result["path_length"] = 0
            result["error"] = str(exc)
        return result
