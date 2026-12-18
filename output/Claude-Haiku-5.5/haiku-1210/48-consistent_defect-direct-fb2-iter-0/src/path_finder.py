"""Unified entry point for the maze pathfinding algorithms."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from config import PATH_VALUE, SUPPORTED_SOLVERS
from maze_validator import MazeValidator
from utils.grid import in_bounds, normalize_point


class PathFinder:
    """Runs DFS, BFS or A* on a maze matrix (0 = path, 1 = wall)."""

    SUPPORTED_ALGORITHMS = SUPPORTED_SOLVERS

    def __init__(self):
        self._solvers = {
            "dfs": dfs_solver.solve,
            "bfs": bfs_solver.solve,
            "astar": astar_solver.solve,
        }

    @staticmethod
    def _empty_result(algorithm, error):
        return {
            "success": False,
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "visit_order": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": error,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze.

        Returns a dict with keys: success, algorithm, found_solution, path,
        explored_nodes_count, path_length, search_time, visit_order, error.
        Coordinates are [row, column] lists; path runs from start to end.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        result = self._empty_result(str(algorithm), None)
        try:
            if name not in self._solvers:
                raise ValueError(f"unsupported algorithm {algorithm!r}; choose from {SUPPORTED_SOLVERS}")
            errors = MazeValidator().check_structure(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            start = normalize_point(start_point, "start_point")
            end = normalize_point(end_point, "end_point")
            for label, point in (("start_point", start), ("end_point", end)):
                if not in_bounds(maze_matrix.shape, point):
                    raise ValueError(
                        f"{label} {list(point)} is out of bounds for maze of shape {maze_matrix.shape}"
                    )
                if maze_matrix[point] != PATH_VALUE:
                    raise ValueError(f"{label} {list(point)} is a wall cell")
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        raw = self._solvers[name](maze_matrix, start, end)
        result.update(
            success=True,
            algorithm=name,
            found_solution=raw["found_solution"],
            path=raw["path"],
            visit_order=raw["visit_order"],
            explored_nodes_count=raw["explored_nodes_count"],
            path_length=raw["path_length"],
            search_time=raw["search_time"],
        )
        return result
