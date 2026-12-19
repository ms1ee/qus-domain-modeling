"""Unified pathfinding interface dispatching to the DFS, BFS and A* solvers."""
from __future__ import annotations

from typing import Any, Callable, Dict, Tuple

from algorithms.astar_solver import solve as astar_solve
from algorithms.bfs_solver import solve as bfs_solve
from algorithms.common import error_result
from algorithms.dfs_solver import solve as dfs_solve


class PathFinder:
    """Facade over the individual pathfinding algorithms."""

    def __init__(self) -> None:
        self._solvers: Dict[str, Callable[[Any, Any, Any], Dict[str, Any]]] = {
            "dfs": dfs_solve,
            "bfs": bfs_solve,
            "astar": astar_solve,
        }

    @property
    def supported_algorithms(self) -> Tuple[str, ...]:
        """Names of the supported pathfinding algorithms."""
        return tuple(self._solvers)

    def solve(
        self,
        algorithm: str,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
    ) -> Dict[str, Any]:
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive).
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            Dictionary with found_solution (bool), path (list of [row, column]),
            explored_nodes_count (int), path_length (int), search_time (float)
            and error (None on success, otherwise a message).
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        solver = self._solvers.get(name)
        if solver is None:
            return error_result(
                str(algorithm),
                f"unsupported pathfinding algorithm {algorithm!r}; "
                f"expected one of {', '.join(self._solvers)}",
            )
        try:
            return solver(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return error_result(name, str(exc))
