"""Algorithm performance comparison and maze complexity evaluation."""

import tracemalloc
from typing import Dict, List, Optional, Tuple

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import parse_point
from maze_validator import MazeValidator
from path_finder import PathFinder

DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")
SPACE_COMPLEXITY = {
    "dfs": "O(V) (visited map + stack)",
    "bfs": "O(V) (visited map + queue)",
    "astar": "O(V) (visited map + open heap)",
}
TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V)",
}


def default_endpoints(maze: np.ndarray) -> Tuple[List[int], List[int]]:
    """Return (first open cell, last open cell) in row-major order."""
    open_cells = np.argwhere(maze == 0)
    if len(open_cells) == 0:
        raise ValueError("maze contains no open paths")
    first = open_cells[0]
    last = open_cells[-1]
    return [int(first[0]), int(first[1])], [int(last[0]), int(last[1])]


class PerformanceAnalyzer:
    """Runs several pathfinding algorithms repeatedly and compares them."""

    def __init__(self, iterations: int = 3) -> None:
        self.iterations: int = self._check_iterations(iterations)
        self.path_finder = PathFinder()
        self.validator = MazeValidator()

    @staticmethod
    def _check_iterations(value) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 1:
            raise ValueError(f"iterations must be a positive integer, got {value!r}")
        return int(value)

    @staticmethod
    def _failure(message: str) -> dict:
        return {
            "success": False,
            "error": message,
            "recommendations": [],
        }

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None) -> dict:
        """Compare algorithms on one maze.

        Returns a dict with keys: success, error, iterations, algorithms,
        avg_search_time, avg_nodes_explored, path_lengths, found_solution,
        peak_memory_bytes, space_complexity, time_complexity, recommendations.
        """
        try:
            iters = self._check_iterations(
                iterations if iterations is not None else self.iterations
            )
        except ValueError as exc:
            return self._failure(str(exc))

        raw_algorithms = list(algorithms) if algorithms is not None else list(DEFAULT_ALGORITHMS)
        if not raw_algorithms:
            return self._failure("no algorithms specified for comparison")

        keys: List[str] = []
        for raw in raw_algorithms:
            key = PathFinder.normalize_algorithm(raw)
            if key is None:
                return self._failure(f"unsupported algorithm {raw!r}")
            if key not in keys:
                keys.append(key)

        errors = self.validator.check_format(maze_matrix)
        if errors:
            return self._failure("; ".join(errors))
        maze = np.asarray(maze_matrix)
        try:
            if start_point is None or end_point is None:
                start, end = default_endpoints(maze)
            else:
                start = list(parse_point(start_point, "start_point"))
                end = list(parse_point(end_point, "end_point"))
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        validation = self.validator.validate(maze, start, end)
        if not validation["valid"]:
            return self._failure("; ".join(validation["error_messages"]))

        report = {
            "success": True,
            "error": None,
            "iterations": iters,
            "algorithms": keys,
            "avg_search_time": {},
            "avg_nodes_explored": {},
            "path_lengths": {},
            "found_solution": {},
            "peak_memory_bytes": {},
            "space_complexity": {},
            "time_complexity": {},
            "recommendations": [],
        }

        for key in keys:
            times, nodes, lengths = [], [], []
            found_all = True
            for _ in range(iters):
                res = self.path_finder.solve(key, maze, start, end)
                if not res["found_solution"]:
                    found_all = False
                times.append(res["search_time"])
                nodes.append(res["explored_nodes_count"])
                lengths.append(res["path_length"])

            peak = self._peak_memory(key, maze, start, end)
            report["avg_search_time"][key] = float(np.mean(times))
            report["avg_nodes_explored"][key] = float(np.mean(nodes))
            report["path_lengths"][key] = int(lengths[-1])
            report["found_solution"][key] = found_all
            report["peak_memory_bytes"][key] = int(peak)
            report["space_complexity"][key] = SPACE_COMPLEXITY[key]
            report["time_complexity"][key] = TIME_COMPLEXITY[key]

        report["recommendations"] = self._build_recommendations(report)
        return report

    def _peak_memory(self, key: str, maze, start, end) -> int:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self.path_finder.solve(key, maze, start, end)
        _current, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()
        return peak

    @staticmethod
    def _build_recommendations(report: dict) -> List[str]:
        keys = report["algorithms"]
        found = [a for a in keys if report["found_solution"][a]]
        if not found:
            return ["No algorithm found a path between start and end; verify maze connectivity."]

        lengths = report["path_lengths"]
        times = report["avg_search_time"]
        nodes = report["avg_nodes_explored"]
        shortest = min(lengths[a] for a in found)
        optimal = [a for a in found if lengths[a] == shortest]
        fastest = min(found, key=lambda a: times[a])
        fewest = min(found, key=lambda a: nodes[a])

        recs = [
            f"Fastest average search time: {fastest} ({times[fastest]:.6f} s).",
            f"Fewest nodes explored: {fewest} ({nodes[fewest]:.0f} nodes).",
            f"Shortest path length found: {shortest} (optimal algorithms: {', '.join(optimal)}).",
        ]
        if "dfs" in found and "dfs" not in optimal and shortest > 0:
            extra = (lengths["dfs"] - shortest) / shortest * 100.0
            recs.append(
                f"DFS path is {extra:.1f}% longer than optimal ({lengths['dfs']} vs {shortest}); "
                "use DFS only when any valid path is acceptable and memory is constrained."
            )
        if "bfs" in optimal:
            recs.append(
                "BFS guarantees the shortest path and suits multi-path mazes where path optimality matters."
            )
        if "astar" in found and "bfs" in found and nodes["bfs"] > 0:
            saving = (1.0 - nodes["astar"] / nodes["bfs"]) * 100.0
            if "astar" in optimal and saving > 0:
                recs.append(
                    f"A* returns an optimal path while exploring {saving:.1f}% fewer nodes than BFS; "
                    "recommended for large or complex mazes."
                )
            elif "astar" in optimal:
                recs.append(
                    "A* returns an optimal path with comparable exploration to BFS on this maze."
                )

        if "astar" in optimal and "bfs" in optimal:
            recommended = "astar" if nodes["astar"] <= nodes["bfs"] else "bfs"
        elif optimal:
            recommended = optimal[0]
        else:
            recommended = fastest
        recs.append(f"Recommended algorithm for this maze: {recommended}.")
        return recs


class ComplexityEvaluator:
    """Scores maze complexity from path length, branch points and dead ends."""

    DEFAULT_WEIGHTS = {"path_length": 0.5, "branch_points": 0.3, "dead_ends": 0.2}
    DIFFICULTY_THRESHOLDS = ((30.0, "Easy"), (80.0, "Medium"), (150.0, "Hard"))

    def __init__(self, weighting_factors: Optional[Dict[str, float]] = None) -> None:
        self.weighting_factors: Dict[str, float] = dict(self.DEFAULT_WEIGHTS)
        if weighting_factors:
            for key, value in weighting_factors.items():
                if key in self.weighting_factors:
                    self.weighting_factors[key] = float(value)

    def _difficulty(self, score: float) -> str:
        for threshold, label in self.DIFFICULTY_THRESHOLDS:
            if score < threshold:
                return label
        return "Very Hard"

    def evaluate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Evaluate a maze. Returns a complexity report dict."""
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "maze_shape": None,
        }
        errors = MazeValidator().check_format(maze_matrix)
        if errors:
            report["error"] = "; ".join(errors)
            return report
        maze = np.asarray(maze_matrix)
        report["maze_shape"] = list(maze.shape)
        try:
            if start_point is None or end_point is None:
                start, end = default_endpoints(maze)
            else:
                start = list(parse_point(start_point, "start_point"))
                end = list(parse_point(end_point, "end_point"))
            search = BFSSolver().solve(maze, start, end)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        path_length = search.path_length if search.found_solution else 0

        open_mask = maze == 0
        padded = np.pad(open_mask.astype(np.uint8), 1, mode="constant")
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])[open_mask]
        dead_ends = int(np.sum(degree == 1))
        branch_points = int(np.sum(degree >= 3))

        w = self.weighting_factors
        score = (w["path_length"] * path_length
                 + w["branch_points"] * branch_points
                 + w["dead_ends"] * dead_ends)
        report.update(
            success=True,
            complexity_score=round(float(score), 2),
            path_length=int(path_length),
            branch_points=branch_points,
            dead_ends=dead_ends,
            difficulty_level=self._difficulty(score),
        )
        return report
