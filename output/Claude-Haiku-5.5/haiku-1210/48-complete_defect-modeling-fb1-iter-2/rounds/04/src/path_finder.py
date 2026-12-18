"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SOLVERS = {
    "dfs": DFSSolver,
    "bfs": BFSSolver,
    "astar": AStarSolver,
}


class PathFinder:
    """Dispatch pathfinding requests to the requested algorithm."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the given algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: maze matrix (0 open, 1 wall).
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with keys: success, algorithm, found_solution, path,
            explored_nodes_count, path_length, search_time, error.
            On invalid input, success and found_solution are False and
            error contains a description of the problem.
        """
        result = {
            "success": False,
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": None,
        }
        try:
            name = str(algorithm).lower()
            if name not in SOLVERS:
                raise ValueError(
                    f"unsupported pathfinding algorithm '{algorithm}'; choose from dfs, bfs, astar"
                )
            solver = SOLVERS[name]()
            outcome = solver.solve(maze_matrix, start_point, end_point)
            result.update(outcome)
            result["success"] = True
            result["algorithm"] = name
        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)
        return result
