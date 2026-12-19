"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import statistics
import tracemalloc

import numpy as np

from algorithms.common import (
    bfs_distances,
    is_int_like,
    neighbors_of,
    normalize_algorithm_name,
    parse_point,
    validate_maze_matrix,
)
from config import (
    COMPLEXITY_DIFFICULTY_LEVELS,
    DEFAULT_ITERATIONS,
    MAZE_PATH_VALUE,
    SUPPORTED_SOLVERS,
)
from path_finder import PathFinder

ALGORITHM_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}

TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V)",
}

SPACE_COMPLEXITY = {
    "dfs": "O(V): explicit stack and parent map, usually low memory for single-path search",
    "bfs": "O(V): FIFO queue and parent map, the frontier can be wide",
    "astar": "O(V): open priority queue and g-score map",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._path_finder = PathFinder()

    # ------------------------------------------------------------------
    # Algorithm comparison
    # ------------------------------------------------------------------
    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms,
                           iterations=DEFAULT_ITERATIONS):
        """Benchmark several solvers on one maze.

        Returns a dict with success, error, results (per algorithm), time_comparison,
        explored_comparison, path_length_comparison, space_complexity and
        recommendations (list of strings).
        """
        try:
            if not is_int_like(iterations) or iterations < 1:
                raise ValueError("iterations must be a positive integer.")
            if isinstance(algorithms, str):
                algorithms = [algorithms]
            if not algorithms:
                raise ValueError("algorithms must contain at least one algorithm name.")
            keys = []
            for name in algorithms:
                key = normalize_algorithm_name(name, SUPPORTED_SOLVERS)
                if key not in keys:
                    keys.append(key)
            grid = validate_maze_matrix(maze_matrix)
            start = parse_point(start_point, grid.shape, "start_point")
            end = parse_point(end_point, grid.shape, "end_point")
        except ValueError as exc:
            return self._error_report(str(exc))

        results = {}
        for key in keys:
            runs = []
            for _ in range(int(iterations)):
                res = self._path_finder.solve(key, grid, start, end)
                if res.get("error"):
                    return self._error_report(res["error"])
                runs.append(res)
            times = [r["search_time"] for r in runs]
            explored = [r["explored_nodes_count"] for r in runs]
            peak_bytes = self._measure_peak_memory(key, grid, start, end)
            results[key] = {
                "label": ALGORITHM_LABELS[key],
                "found_solution": all(r["found_solution"] for r in runs),
                "avg_search_time": statistics.mean(times),
                "min_search_time": min(times),
                "max_search_time": max(times),
                "stdev_search_time": statistics.stdev(times) if len(times) > 1 else 0.0,
                "avg_explored_nodes": statistics.mean(explored),
                "path_length": runs[-1]["path_length"],
                "peak_memory_kb": round(peak_bytes / 1024.0, 3),
                "time_complexity": TIME_COMPLEXITY[key],
                "space_complexity": SPACE_COMPLEXITY[key],
                "iterations": int(iterations),
            }

        return {
            "success": True,
            "error": None,
            "results": results,
            "time_comparison": {v["label"]: v["avg_search_time"] for v in results.values()},
            "explored_comparison": {v["label"]: v["avg_explored_nodes"] for v in results.values()},
            "path_length_comparison": {v["label"]: v["path_length"] for v in results.values()},
            "space_complexity": {v["label"]: v["space_complexity"] for v in results.values()},
            "recommendations": self._build_recommendations(results),
        }

    def _measure_peak_memory(self, key, grid, start, end):
        started = not tracemalloc.is_tracing()
        if started:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self._path_finder.solve(key, grid, start, end)
        _, peak = tracemalloc.get_traced_memory()
        if started:
            tracemalloc.stop()
        return peak

    @staticmethod
    def _error_report(message):
        return {
            "success": False,
            "error": message,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }

    @staticmethod
    def _build_recommendations(results):
        recs = []
        found = [k for k, v in results.items() if v["found_solution"]]
        if not found:
            return [
                "No algorithm found a path between start_point and end_point; "
                "verify that the two points are connected in the maze."
            ]

        fastest = min(found, key=lambda k: results[k]["avg_search_time"])
        recs.append(
            f"{ALGORITHM_LABELS[fastest]} had the lowest average search time "
            f"({results[fastest]['avg_search_time']:.6f} s); prefer it when runtime is the "
            "main concern on this maze."
        )

        fewest = min(found, key=lambda k: results[k]["avg_explored_nodes"])
        recs.append(
            f"{ALGORITHM_LABELS[fewest]} explored the fewest nodes "
            f"({results[fewest]['avg_explored_nodes']:.1f} on average); prefer it when the "
            "number of expanded nodes matters."
        )

        shortest = min(results[k]["path_length"] for k in found)
        optimal = [k for k in found if results[k]["path_length"] == shortest]
        recs.append(
            f"The shortest path has {shortest} cells; "
            f"{', '.join(ALGORITHM_LABELS[k] for k in optimal)} returned an optimal path. "
            "BFS and A* guarantee the shortest path, so use them when optimality is required."
        )

        if "dfs" in found and results["dfs"]["path_length"] > shortest:
            recs.append(
                "DFS returned a longer-than-optimal path on this maze; use DFS only when any "
                "valid path is acceptable and memory is limited."
            )

        if {"bfs", "astar"} <= set(found):
            bfs_nodes = results["bfs"]["avg_explored_nodes"]
            astar_nodes = results["astar"]["avg_explored_nodes"]
            ratio = astar_nodes / bfs_nodes if bfs_nodes > 0 else 1.0
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS while keeping "
                    "the optimal path length; A* is recommended for larger or more complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS on this maze; "
                    "the heuristic gain is small here, so BFS remains a simple optimal choice "
                    "for small or simple mazes."
                )
        return recs

    # ------------------------------------------------------------------
    # Complexity evaluation
    # ------------------------------------------------------------------
    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        Path length is the longest shortest path inside the maze (estimated by a
        double BFS sweep, in cells). Branch points (>= 3 passable neighbours) and
        dead ends (exactly 1 passable neighbour) are counted separately and are not
        part of the path length. The complexity score (0-100) combines junction
        density and relative path length.
        """
        try:
            grid = validate_maze_matrix(maze_matrix)
        except ValueError as exc:
            return self._complexity_failure(str(exc))

        passable = np.argwhere(grid == MAZE_PATH_VALUE)
        total_passable = int(passable.shape[0])
        if total_passable == 0:
            return self._complexity_failure("Maze has no passable cells.")

        branch_points = 0
        dead_ends = 0
        for row, col in passable:
            count = sum(1 for _ in neighbors_of(grid, int(row), int(col)))
            if count >= 3:
                branch_points += 1
            elif count == 1:
                dead_ends += 1

        first = (int(passable[0][0]), int(passable[0][1]))
        _, order = bfs_distances(grid, first)
        far = order[-1]
        dist, _ = bfs_distances(grid, far)
        path_length = max(dist.values()) + 1

        junction_ratio = (branch_points + dead_ends) / total_passable
        path_ratio = path_length / total_passable
        score = 100.0 * (0.5 * junction_ratio + 0.5 * path_ratio)
        score = round(min(100.0, max(0.0, score)), 2)

        difficulty = COMPLEXITY_DIFFICULTY_LEVELS[-1][1]
        for upper, label in COMPLEXITY_DIFFICULTY_LEVELS:
            if score < upper:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "passable_cells": total_passable,
            "difficulty": difficulty,
        }

    @staticmethod
    def _complexity_failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "passable_cells": 0,
            "difficulty": None,
        }
