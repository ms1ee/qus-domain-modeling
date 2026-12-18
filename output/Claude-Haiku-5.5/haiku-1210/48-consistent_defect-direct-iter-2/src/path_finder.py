"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from algorithms.grid_utils import prepare_problem


class PathFinder:
    """Runs a named pathfinding algorithm on a maze."""

    SOLVERS = {
        "dfs": solve_dfs,
        "bfs": solve_bfs,
        "astar": solve_astar,
    }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two cells.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D maze (0 = path, 1 = wall).
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with found_solution (bool), path (list of [row, col] from start
            to end), explored_nodes_count, path_length (number of cells in the
            path), search_time (seconds), visit_order, algorithm and error
            (None unless the input was invalid).
        """
        algo = str(algorithm).lower() if algorithm is not None else ""
        result = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visit_order": [],
            "algorithm": algo,
            "error": None,
        }
        try:
            if algo not in self.SOLVERS:
                raise ValueError(
                    f"unsupported pathfinding algorithm {algorithm!r}; "
                    f"choose from {tuple(self.SOLVERS)}"
                )
            arr, start, end = prepare_problem(maze_matrix, start_point, end_point)
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        raw = self.SOLVERS[algo](arr, start, end)
        path = [[int(r), int(c)] for r, c in raw["path"]]
        result.update(
            found_solution=bool(raw["found_solution"]),
            path=path,
            explored_nodes_count=int(raw["explored_nodes_count"]),
            path_length=len(path),
            search_time=float(raw["search_time"]),
            visit_order=[[int(r), int(c)] for r, c in raw["visit_order"]],
        )
        return result
