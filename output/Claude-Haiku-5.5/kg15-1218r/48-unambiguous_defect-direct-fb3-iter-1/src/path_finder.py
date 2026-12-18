"""Unified pathfinding facade."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import build_result

_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
}


class PathFinder:
    """Dispatches pathfinding requests to DFS, BFS or A* solvers."""

    def __init__(self):
        self._solvers = {
            "dfs": dfs_solver.solve,
            "bfs": bfs_solver.solve,
            "astar": astar_solver.solve,
        }

    def available_algorithms(self):
        """Return the supported algorithm names."""
        return list(self._solvers.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive; "A*" accepted).
            maze_matrix: 2D numeric ndarray with 0 (path) and 1 (wall).
            start_point, end_point: [row, col] coordinates.

        Returns:
            dict with keys: found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int, number of steps),
            search_time (float seconds), algorithm (str), error (str or None).
        """
        key = str(algorithm).strip().lower()
        name = _ALIASES.get(key)
        if name is None:
            return build_result(
                str(algorithm),
                False,
                [],
                0,
                0.0,
                error=(
                    f"unsupported algorithm '{algorithm}'; "
                    f"choose from {', '.join(self._solvers)}"
                ),
            )
        try:
            return self._solvers[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            return build_result(name, False, [], 0, 0.0, error=f"unexpected error: {exc}")
