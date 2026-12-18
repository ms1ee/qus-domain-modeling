"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import SOLVER_ALGORITHMS, normalize_algorithm

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Dispatch pathfinding requests to the selected algorithm."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm ("dfs", "bfs" or "astar").

        Returns:
            dict with keys success, algorithm, found_solution, path,
            explored_nodes_count, path_length, search_time, visit_order, error.
            Errors never raise; they are reported via success=False and error.
        """
        try:
            name = normalize_algorithm(algorithm, SOLVER_ALGORITHMS)
        except ValueError as exc:
            return self._failure(str(algorithm), str(exc))

        try:
            result = SOLVERS[name](maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._failure(name, f"invalid input for {name}: {exc}")
        except Exception as exc:  # pragma: no cover - safety net
            return self._failure(name, f"unexpected error in {name}: {exc}")

        result.update({"success": True, "algorithm": name, "error": None})
        return result

    def available_algorithms(self):
        """Return the list of supported solver names."""
        return list(SOLVER_ALGORITHMS)

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visit_order": [],
            "error": message,
        }
