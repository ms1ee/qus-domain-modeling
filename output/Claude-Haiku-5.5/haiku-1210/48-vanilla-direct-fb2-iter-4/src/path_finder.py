"""Unified pathfinding facade (DFS / BFS / A*)."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from algorithms.base import search_failure


class PathFinder:
    """Dispatch pathfinding requests to the concrete solver implementations."""

    ALIASES = {
        "dfs": "dfs",
        "bfs": "bfs",
        "astar": "astar",
        "a*": "astar",
        "a_star": "astar",
        "a-star": "astar",
    }

    def __init__(self):
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    @property
    def supported_algorithms(self):
        """Canonical names of the supported algorithms."""
        return ["dfs", "bfs", "astar"]

    @classmethod
    def resolve_algorithm(cls, algorithm):
        """Return the canonical algorithm name, or None when unsupported."""
        if not isinstance(algorithm, str):
            return None
        return cls.ALIASES.get(algorithm.strip().lower())

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the requested algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 0/1 numpy array (0 = path, 1 = wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time
            (float seconds), algorithm and error (None or message).
        """
        key = self.resolve_algorithm(algorithm)
        if key is None:
            return search_failure(
                str(algorithm),
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
        return self._solvers[key].solve(maze_matrix, start_point, end_point)
