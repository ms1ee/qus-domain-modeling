"""Unified pathfinding interface over DFS, BFS and A*."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import to_list_point, to_point
from algorithms.dfs_solver import solve_dfs
from maze_validator import MazeValidator, to_binary_matrix

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}


def normalize_algorithm(name):
    """Return the canonical solver name ("dfs", "bfs", "astar") or None.

    Matching ignores case and surrounding/inner whitespace, and accepts
    aliases such as "A*", "A_Star" and "a-star".
    """
    if not isinstance(name, str):
        return None
    key = name.strip().lower().replace(" ", "")
    return ALGORITHM_ALIASES.get(key)


class PathFinder:
    """Runs a named pathfinding algorithm on a maze."""

    def __init__(self):
        self._validator = MazeValidator()

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar" (aliases such as "A*" are accepted).
            maze_matrix: 2-D array of 0 (path) and 1 (wall).
            start_point, end_point: [row, col] coordinates on open cells.

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count, path_length (number of coordinates in path),
            search_time (seconds), algorithm and error (None or message).
        """
        result = {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": None,
        }
        try:
            name = normalize_algorithm(algorithm)
            if name is None:
                raise ValueError(
                    f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar"
                )
            check = self._validator.validate_for_search(maze_matrix, start_point, end_point)
            if not check["valid"]:
                raise ValueError(check["message"])

            matrix = to_binary_matrix(maze_matrix)
            start = to_point(start_point)
            end = to_point(end_point)
            raw = SOLVERS[name](matrix, start, end)

            path = [to_list_point(p) for p in raw["path"]]
            result.update(
                found_solution=raw["found_solution"],
                path=path,
                explored_nodes_count=raw["explored_nodes_count"],
                path_length=len(path),
                search_time=raw["search_time"],
            )
            if not raw["found_solution"]:
                result["error"] = "no path found between start and end points"
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result
