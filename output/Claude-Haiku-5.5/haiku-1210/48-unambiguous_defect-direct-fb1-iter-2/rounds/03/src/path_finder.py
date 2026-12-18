"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import normalize_algorithm
from algorithms.dfs_solver import solve_dfs


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D 0/1 maze (0 = path, 1 = wall).
            start_point, end_point: [row, col] coordinates.

        Returns dict with found_solution (bool), path (list of [row, col]),
        explored_nodes_count (int), path_length (int steps), search_time (float),
        algorithm (str) and error (None or message).
        """
        try:
            name = normalize_algorithm(algorithm, self.SOLVERS)
        except ValueError as exc:
            return self._error(
                algorithm if isinstance(algorithm, str) else None, str(exc)
            )
        try:
            result = self.SOLVERS[name](maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._error(name, str(exc))
        result["algorithm"] = name
        result["error"] = None
        return result

    @staticmethod
    def _error(algorithm, message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }
