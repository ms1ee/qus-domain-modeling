"""Unified pathfinding interface for DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms import astar_solver, bfs_solver, dfs_solver
from config import SOLVING_ALGORITHMS, normalize_algorithm
from core_utils import check_maze_matrix, validate_endpoints


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    SOLVERS = {
        "dfs": dfs_solver.solve,
        "bfs": bfs_solver.solve,
        "astar": astar_solver.solve,
    }

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve the maze with the chosen algorithm ("dfs", "bfs" or "astar").

        Returns dict with: found_solution (bool), path ([row, col] list, empty if none),
        explored_nodes_count, path_length, search_time, algorithm, error (None on success).
        Invalid input yields found_solution False and a descriptive error message.
        """
        failure: Dict[str, Any] = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": None,
        }
        try:
            name = normalize_algorithm(algorithm)
            if name is None or name not in SOLVING_ALGORITHMS:
                raise ValueError(
                    f"unsupported pathfinding algorithm '{algorithm}', choose from {list(SOLVING_ALGORITHMS)}"
                )
            maze = check_maze_matrix(maze_matrix)
            start, end = validate_endpoints(maze, start_point, end_point)
            stats = self.SOLVERS[name](maze, list(start), list(end))
            failure.update({
                "found_solution": stats["found_solution"],
                "path": stats["path"],
                "explored_nodes_count": stats["explored_nodes_count"],
                "path_length": stats["path_length"],
                "search_time": stats["search_time"],
                "algorithm": name,
            })
        except (TypeError, ValueError) as exc:
            failure["error"] = str(exc)
        return failure
