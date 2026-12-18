"""Algorithm performance comparison and maze complexity evaluation."""

import time
import tracemalloc
from datetime import datetime

import numpy as np

from algorithms.common import check_maze_matrix
from config import DEFAULT_ITERATIONS
from maze_validator import count_open_regions  # noqa: F401  (kept for consumers)
from path_finder import PathFinder

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
}
ALGORITHM_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}


def _error(message):
    return {"success": False, "error": message, "metrics": [], "report": "",
            "recommendations": []}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on the same maze."""

    def __init__(self, iterations=DEFAULT_ITERATIONS):
        self.iterations = iterations
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None):
        """Run each algorithm repeatedly and build a comparison report.

        Returns a dict with success, error, iterations, metrics (list of
        per-algorithm dicts), report (text), recommendations (list[str]) and
        generated_at.
        """
        if algorithms is None:
            algorithms = ["dfs", "bfs", "astar"]
        if iterations is None:
            iterations = self.iterations
        if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
            return _error("iterations must be a positive integer")
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return _error("algorithms must be a non-empty list of algorithm names")
        error = check_maze_matrix(maze_matrix)
        if error is not None:
            return _error(error)

        names = []
        for algorithm in algorithms:
            key = ALGORITHM_ALIASES.get(str(algorithm).strip().lower())
            if key is None:
                return _error(f"unsupported algorithm {algorithm!r}; "
                              f"choose from dfs, bfs, astar")
            if key not in names:
                names.append(key)

        metrics = []
        for key in names:
            times = []
            last = None
            for _ in range(iterations):
                result = self.path_finder.solve(key, maze_matrix, start_point, end_point)
                if result["error"]:
                    return _error(result["error"])
                times.append(result["search_time"])
                last = result
            space = self._measure_space(key, maze_matrix, start_point, end_point)
            metrics.append({
                "algorithm_name": key,
                "label": ALGORITHM_LABELS[key],
                "average_search_time": sum(times) / len(times),
                "nodes_explored": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "found_solution": last["found_solution"],
                "space_usage": space,
            })

        return {
            "success": True,
            "error": None,
            "iterations": iterations,
            "metrics": metrics,
            "report": self._format_report(metrics, iterations),
            "recommendations": self._build_recommendations(metrics),
            "generated_at": datetime.now().isoformat(timespec="seconds"),
        }

    def _measure_space(self, key, maze_matrix, start_point, end_point):
        """Peak extra memory (bytes) used by one search run."""
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            before = tracemalloc.get_traced_memory()[0]
            self.path_finder.solve(key, maze_matrix, start_point, end_point)
            peak = tracemalloc.get_traced_memory()[1]
            return int(max(0, peak - before))
        finally:
            if not was_tracing:
                tracemalloc.stop()

    @staticmethod
    def _format_report(metrics, iterations):
        lines = [
            "Algorithm performance comparison",
            f"Iterations per algorithm: {iterations}",
            "",
            f"{'Algorithm':<10}{'Avg time (s)':>16}{'Explored':>12}"
            f"{'Path length':>14}{'Peak memory (B)':>18}",
        ]
        for m in metrics:
            lines.append(
                f"{m['label']:<10}{m['average_search_time']:>16.6f}"
                f"{m['nodes_explored']:>12}{m['path_length']:>14}"
                f"{m['space_usage']:>18}"
            )
        return "\n".join(lines)

    @staticmethod
    def _build_recommendations(metrics):
        found = [m for m in metrics if m["found_solution"]]
        if not found:
            return ["No compared algorithm found a path; verify that the start and "
                    "end points are connected in this maze."]
        recs = []
        fastest = min(found, key=lambda m: m["average_search_time"])
        recs.append(f"Fastest on this maze: {fastest['label']} "
                    f"(average {fastest['average_search_time']:.6f} s).")
        fewest = min(found, key=lambda m: m["nodes_explored"])
        recs.append(f"Fewest nodes explored: {fewest['label']} "
                    f"({fewest['nodes_explored']} nodes).")

        shortest_len = min(m["path_length"] for m in found)
        shortest_labels = [m["label"] for m in found if m["path_length"] == shortest_len]
        recs.append(f"Shortest path length is {shortest_len}, found by "
                    f"{', '.join(shortest_labels)}. BFS and A* always return a shortest "
                    f"path, so prefer them when optimality matters.")

        by_name = {m["algorithm_name"]: m for m in found}
        if "dfs" in by_name and by_name["dfs"]["path_length"] > shortest_len:
            recs.append(f"DFS returned a path of length {by_name['dfs']['path_length']}, "
                        f"longer than the shortest ({shortest_len}); DFS suits single-path "
                        f"scenarios where any valid route is acceptable.")
        if "bfs" in by_name and "astar" in by_name:
            bfs_n = by_name["bfs"]["nodes_explored"]
            astar_n = by_name["astar"]["nodes_explored"]
            if bfs_n > 0 and astar_n <= 0.8 * bfs_n:
                reduction = 100.0 * (bfs_n - astar_n) / bfs_n
                recs.append(f"A* explored {reduction:.0f}% fewer nodes than BFS; A* is "
                            f"recommended for large or complex mazes.")
            else:
                recs.append("A* explored a similar number of nodes to BFS on this maze; "
                            "BFS is a simple and reliable choice for small or multi-path mazes.")
        least = min(found, key=lambda m: m["space_usage"])
        recs.append(f"Lowest peak memory: {least['label']} ({least['space_usage']} bytes).")
        return recs


class ComplexityEvaluator:
    """Scores how complex a maze is to solve."""

    @staticmethod
    def _difficulty(score):
        if score < 20:
            return "easy"
        if score < 60:
            return "medium"
        if score < 120:
            return "hard"
        return "expert"

    def evaluate(self, maze_matrix):
        """Evaluate a maze.

        Path length is measured between the first and last open cells in
        row-major order. Returns a dict with success, error, complexity_score,
        path_length, branch_points, dead_ends, open_cells, difficulty_level.
        """
        error = check_maze_matrix(maze_matrix)
        if error is not None:
            return {"success": False, "error": error}
        if not np.isin(maze_matrix, [0, 1]).all():
            return {"success": False, "error": "maze_matrix must contain only 0 and 1 values"}
        open_mask = maze_matrix == 0
        open_cells = np.argwhere(open_mask)
        if open_cells.size == 0:
            return {"success": False, "error": "maze has no open (0) cells"}

        padded = np.pad(open_mask.astype(np.int32), 1)
        counts = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])
        open_counts = counts[open_mask]
        branch_points = int(np.count_nonzero(open_counts >= 3))
        dead_ends = int(np.count_nonzero(open_counts == 1))

        first = [int(open_cells[0][0]), int(open_cells[0][1])]
        last = [int(open_cells[-1][0]), int(open_cells[-1][1])]
        solved = self_path = PathFinder().solve("bfs", maze_matrix, first, last)
        path_length = solved["path_length"] if solved["found_solution"] else 0

        score = round(0.5 * path_length + 0.3 * branch_points + 0.2 * dead_ends, 2)
        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": int(open_cells.shape[0]),
            "difficulty_level": self._difficulty(score),
        }
