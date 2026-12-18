"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms._common import normalize_name
from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatch pathfinding requests to the selected algorithm."""

    def __init__(self):
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def supported_algorithms(self):
        """Return the list of supported algorithm names."""
        return list(self._solvers)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Coordinates use [row, col]. The returned path lists coordinates from
        start to end. Returns dict with keys: success, error, message, algorithm,
        found_solution, path, explored_nodes_count, path_length, search_time,
        visit_order.
        """
        result = {
            "success": False,
            "error": None,
            "message": None,
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visit_order": [],
        }
        try:
            name = normalize_name(algorithm)
        except Exception as exc:  # noqa: BLE001
            result["error"] = str(exc)
            return result
        result["algorithm"] = name

        solver = self._solvers.get(name)
        if solver is None:
            result["error"] = (
                f"unsupported algorithm '{algorithm}'; choose from {', '.join(self._solvers)}"
            )
            return result

        try:
            raw = solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"{name} search failed: {exc}"
            return result

        result.update(
            success=True,
            found_solution=raw["found_solution"],
            path=raw["path"],
            explored_nodes_count=raw["explored_nodes_count"],
            path_length=raw["path_length"],
            search_time=raw["search_time"],
            visit_order=raw["visit_order"],
        )
        if not raw["found_solution"]:
            result["message"] = "no path exists between the start and end points"
        return result
