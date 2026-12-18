"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import make_error_solver_result
from algorithms.dfs_solver import solve_dfs
from config import SUPPORTED_SOLVERS


class PathFinder:
    """Facade that dispatches to a named pathfinding algorithm."""

    SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the named algorithm ("dfs", "bfs" or "astar").

        Returns a dict with keys: found_solution (bool), path (list of [row, col]),
        explored_nodes_count (int), path_length (int, number of steps),
        search_time (float seconds), success (bool) and error (str or None).
        Invalid inputs produce success=False with a descriptive error.
        """
        if not isinstance(algorithm, str):
            return make_error_solver_result(str(algorithm), "algorithm must be a string")
        name = algorithm.strip().lower()
        solver = self.SOLVERS.get(name)
        if solver is None:
            return make_error_solver_result(
                name,
                f"unsupported algorithm '{algorithm}'; choose from {', '.join(SUPPORTED_SOLVERS)}",
            )
        try:
            return solver(maze_matrix, start_point, end_point)
        except Exception as exc:  # the public interface must never crash
            return make_error_solver_result(name, f"{type(exc).__name__}: {exc}")
