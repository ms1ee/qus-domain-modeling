"""Algorithm performance comparison and maze complexity evaluation."""

import math
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import NEIGHBOR_OFFSETS, PATH_VALUE, coerce_maze_matrix
from path_finder import SUPPORTED_ALGORITHMS, PathFinder

DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")


class PerformanceAnalyzer:
    """Run several pathfinding algorithms repeatedly and compare the results."""

    def __init__(self, iterations: int = 5, algorithms: Optional[List[str]] = None):
        self.iterations = iterations
        self.algorithms = list(algorithms) if algorithms is not None else list(DEFAULT_ALGORITHMS)

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Optional[List[str]] = None,
                           iterations: Optional[int] = None) -> Dict[str, Any]:
        """Compare algorithms on one maze.

        Returns a dict with keys: error, iterations, algorithms, found_solution,
        time_statistics, explored_nodes_comparison, path_length_comparison,
        recommendations (list[str]).
        """
        algs = self.algorithms if algorithms is None else algorithms
        iters = self.iterations if iterations is None else iterations
        if isinstance(iters, bool) or not isinstance(iters, (int, np.integer)) or iters < 1:
            return self._error("iterations must be a positive integer")
        if isinstance(algs, str) or not algs:
            return self._error("algorithms must be a non-empty list of algorithm names")

        names: List[str] = []
        for alg in algs:
            key = str(alg).lower().strip()
            if key not in SUPPORTED_ALGORITHMS:
                return self._error(f"unsupported algorithm {alg!r}; choose from dfs, bfs, astar")
            if key not in names:
                names.append(key)

        finder = PathFinder()
        times = {n: [] for n in names}
        explored = {n: [] for n in names}
        lengths: Dict[str, int] = {}
        found: Dict[str, bool] = {}
        for _ in range(int(iters)):
            for name in names:
                res = finder.solve(name, maze_matrix, start_point, end_point)
                if res["error"]:
                    return self._error(res["error"])
                times[name].append(res["search_time"])
                explored[name].append(res["explored_nodes_count"])
                lengths[name] = res["path_length"]
                found[name] = res["found_solution"]

        time_stats = {
            n: {
                "mean_seconds": float(np.mean(t)),
                "min_seconds": float(np.min(t)),
                "max_seconds": float(np.max(t)),
                "std_seconds": float(np.std(t)),
            }
            for n, t in times.items()
        }
        explored_mean = {n: float(np.mean(v)) for n, v in explored.items()}
        recommendations = self._build_recommendations(names, found, lengths, time_stats, explored_mean)
        return {
            "error": None,
            "iterations": int(iters),
            "algorithms": names,
            "found_solution": found,
            "time_statistics": time_stats,
            "explored_nodes_comparison": explored_mean,
            "path_length_comparison": {n: int(lengths[n]) for n in names},
            "recommendations": recommendations,
        }

    @staticmethod
    def _build_recommendations(names, found, lengths, time_stats, explored_mean) -> List[str]:
        recs: List[str] = []
        found_names = [n for n in names if found[n]]
        for n in names:
            if not found[n]:
                recs.append(f"{n.upper()} did not find a path between the given points.")
        if not found_names:
            recs.append("No algorithm found a path; verify maze connectivity with MazeValidator.")
            return recs

        shortest = min(lengths[n] for n in found_names)
        optimal = [n for n in found_names if lengths[n] == shortest]
        best_optimal = min(optimal, key=lambda n: explored_mean[n])
        fastest = min(found_names, key=lambda n: time_stats[n]["mean_seconds"])
        recs.append(
            f"Use {best_optimal.upper()} when the shortest path is required: length {shortest}, "
            f"about {explored_mean[best_optimal]:.0f} nodes explored."
        )
        recs.append(
            f"Fastest search on this maze: {fastest.upper()} "
            f"(mean {time_stats[fastest]['mean_seconds'] * 1000:.3f} ms)."
        )
        if "astar" in optimal and "bfs" in optimal and explored_mean["astar"] < explored_mean["bfs"]:
            recs.append("A* explores fewer nodes than BFS while keeping the optimal path; "
                        "prefer A* for large or complex mazes.")
        for n in found_names:
            if n not in optimal:
                recs.append(
                    f"{n.upper()} returns a path of length {lengths[n]}, "
                    f"{lengths[n] - shortest} steps longer than optimal; use it only when "
                    "any valid path is sufficient."
                )
        return recs

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "error": message,
            "iterations": None,
            "algorithms": [],
            "found_solution": {},
            "time_statistics": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "recommendations": [],
        }


class ComplexityEvaluator:
    """Compute structural complexity metrics for a maze."""

    DIFFICULTY_LEVELS = ((25.0, "easy"), (50.0, "medium"), (80.0, "hard"))

    def __init__(self, evaluation_method: str = "structural"):
        self.evaluation_method = evaluation_method

    def evaluate(self, maze_matrix: Any) -> Dict[str, Any]:
        """Evaluate a maze.

        The score is ``sqrt(rows*cols) * (1 + branch_ratio + dead_end_ratio)
        + 0.1 * path_length``, so larger mazes and more complex structures score higher.
        Path length is the BFS distance between the first and last open cells.
        """
        try:
            maze = coerce_maze_matrix(maze_matrix)
        except ValueError as exc:
            return self._error(str(exc))
        rows, cols = maze.shape
        open_positions = [(int(p[0]), int(p[1])) for p in np.argwhere(maze == PATH_VALUE)]
        if not open_positions:
            return self._error("maze contains no open cells")

        grid = maze.tolist()
        branch = 0
        dead = 0
        for r, c in open_positions:
            n = sum(
                1 for dr, dc in NEIGHBOR_OFFSETS
                if 0 <= r + dr < rows and 0 <= c + dc < cols and grid[r + dr][c + dc] == PATH_VALUE
            )
            if n == 1:
                dead += 1
            elif n >= 3:
                branch += 1

        first, last = open_positions[0], open_positions[-1]
        search = BFSSolver().solve(maze, first, last)
        path_length = search.path_length if search.found_solution else 0

        open_count = len(open_positions)
        branch_ratio = branch / open_count
        dead_ratio = dead / open_count
        score = math.sqrt(rows * cols) * (1.0 + branch_ratio + dead_ratio) + 0.1 * path_length

        difficulty = "expert"
        for limit, label in self.DIFFICULTY_LEVELS:
            if score < limit:
                difficulty = label
                break
        return {
            "error": None,
            "complexity_score": round(float(score), 2),
            "path_length": int(path_length),
            "branch_point_count": int(branch),
            "dead_end_count": int(dead),
            "open_cell_count": int(open_count),
            "difficulty_level": difficulty,
            "evaluation_method": self.evaluation_method,
            "rows": int(rows),
            "columns": int(cols),
        }

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "error": message,
            "complexity_score": None,
            "path_length": None,
            "branch_point_count": None,
            "dead_end_count": None,
            "open_cell_count": None,
            "difficulty_level": None,
            "evaluation_method": None,
            "rows": None,
            "columns": None,
        }
