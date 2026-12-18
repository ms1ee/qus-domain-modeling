"""Unified pathfinding interface dispatching to DFS, BFS and A* solvers."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from config import SUPPORTED_SOLVERS
from maze_utils import make_solver_result

SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}


def normalize_solver_name(name):
    """Map a solver name or spelling variant (e.g. "A*", "a_star") to its canonical key.

    Returns:
        str or None: canonical name ("dfs", "bfs", "astar"), or None if unsupported.
    """
    if not isinstance(name, str):
        return None
    key = name.strip().lower()
    key = key.replace("*", "star").replace("_", "").replace("-", "").replace(" ", "")
    return key if key in SOLVERS else None


class PathFinder:
    """Find paths in mazes with a selectable algorithm."""

    @staticmethod
    def available_algorithms():
        """Return the list of supported solver names."""
        return list(SUPPORTED_SOLVERS)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (also accepts "A*", "a_star", etc.).
            maze_matrix: Maze matrix of 0 (passage) and 1 (wall).
            start_point: Starting [row, col].
            end_point: Ending [row, col].

        Returns:
            dict: keys algorithm, found_solution, path, explored_nodes_count,
            path_length, search_time, error.
        """
        name = normalize_solver_name(algorithm)
        if name is None:
            return make_solver_result(
                str(algorithm),
                False,
                [],
                0,
                0.0,
                error=f"unsupported pathfinding algorithm {algorithm!r}; "
                      f"choose from {list(SUPPORTED_SOLVERS)}",
            )
        try:
            return SOLVERS[name](maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return make_solver_result(name, False, [], 0, 0.0, error=str(exc))
