"""Unified pathfinding interface over DFS, BFS and A* solvers."""
import time

from algorithms import astar_solver, bfs_solver, dfs_solver

SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy array of 0 (open) and 1 (wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            Dict with keys success, algorithm, found_solution, path (list of
            [row, col]), explored_nodes_count, path_length (number of steps),
            search_time and error. Errors are reported in the dict rather
            than raised.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else algorithm
        try:
            if not isinstance(name, str):
                raise ValueError("algorithm must be a string")
            if name not in SOLVERS:
                raise ValueError(
                    f"unknown pathfinding algorithm '{algorithm}'; "
                    f"choose from {sorted(SOLVERS)}"
                )
            result = SOLVERS[name](maze_matrix, start_point, end_point)
            result.update({"success": True, "algorithm": name, "error": None})
            return result
        except (ValueError, TypeError) as exc:
            return {
                "success": False,
                "algorithm": name,
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "error": str(exc),
            }
