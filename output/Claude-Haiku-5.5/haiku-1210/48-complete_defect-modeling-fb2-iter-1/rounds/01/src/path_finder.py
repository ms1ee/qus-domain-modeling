"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import normalize_algorithm, parse_coordinate
from algorithms.dfs_solver import solve_dfs
from config import SOLVER_ALGORITHMS
from maze_validator import MazeValidator

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}

DATA_STRUCTURES = {
    "dfs": "stack",
    "bfs": "queue",
    "astar": "priority queue (heap)",
}


class PathFinder:
    """Solves mazes with a selected algorithm and reports search statistics."""

    def __init__(self):
        self.algorithm_name = None
        self.start_point = None
        self.end_point = None
        self.data_structure = None
        self._validator = MazeValidator()

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D numpy array of 0 (path) and 1 (wall).
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None).
        """
        try:
            name = normalize_algorithm(algorithm, SOLVER_ALGORITHMS)
        except (TypeError, ValueError) as exc:
            return self._failure(algorithm, str(exc))

        validation = self._validator.validate_for_search(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return self._failure(name, "; ".join(validation["error_messages"]))

        start = parse_coordinate(start_point, "start_point")
        end = parse_coordinate(end_point, "end_point")
        self.algorithm_name = name
        self.start_point = [start[0], start[1]]
        self.end_point = [end[0], end[1]]
        self.data_structure = DATA_STRUCTURES[name]

        try:
            result = SOLVERS[name](maze_matrix, start, end)
        except (TypeError, ValueError) as exc:
            return self._failure(name, str(exc))

        result["algorithm"] = name
        result["error"] = None
        if not result["found_solution"]:
            result["error"] = "No path exists between start_point and end_point."
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }
