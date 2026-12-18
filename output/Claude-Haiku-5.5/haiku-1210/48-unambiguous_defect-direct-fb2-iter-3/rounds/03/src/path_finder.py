"""Unified pathfinding API dispatching to DFS, BFS and A* solvers."""

from typing import Any, Dict, List

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from algorithms.search_common import build_result


class PathFinder:
    """Solve mazes with a named algorithm."""

    def __init__(self):
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def available_algorithms(self) -> List[str]:
        """Return the list of supported algorithm names."""
        return list(self._solvers.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Find a path using the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            Dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count, path_length, search_time and error
            (None on success).
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self._solvers:
            return build_result(
                False, [], 0, 0.0,
                f"unsupported algorithm {algorithm!r}; choose one of {self.available_algorithms()}",
            )
        try:
            result = self._solvers[key].solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # keep the program alive on unexpected input
            return build_result(False, [], 0, 0.0, f"search failed: {exc}")
        result["algorithm"] = key
        return result
