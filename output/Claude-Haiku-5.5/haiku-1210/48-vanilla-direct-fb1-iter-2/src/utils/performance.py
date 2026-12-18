"""Performance comparison and maze complexity evaluation."""

import statistics
import tracemalloc
from collections.abc import Iterable

import numpy as np

from algorithms.common import ensure_maze_array, normalize_point
from config import DEFAULT_COMPARE_ALGORITHMS, DEFAULT_ITERATIONS, DIFFICULTY_THRESHOLDS, DIFFICULTY_TOP_LABEL
from path_finder import PathFinder, normalize_algorithm_name

ALGORITHM_PROFILES = {
    "dfs": {
        "label": "DFS",
        "time_complexity": "O(V + E)",
        "space_complexity": "O(V) stack in the worst case",
        "characteristics": "low memory and fast on single-path mazes; path not guaranteed shortest",
    },
    "bfs": {
        "label": "BFS",
        "time_complexity": "O(V + E)",
        "space_complexity": "O(V) queue and parent map",
        "characteristics": "guarantees the shortest path in unweighted mazes",
    },
    "astar": {
        "label": "A*",
        "time_complexity": "O(E log V) worst case with an admissible heuristic",
        "space_complexity": "O(V) open set and cost map",
        "characteristics": "optimal path with fewer expansions guided by Manhattan distance",
    },
}


def _difficulty_label(score):
    for limit, label in DIFFICULTY_THRESHOLDS:
        if score < limit:
            return label
    return DIFFICULTY_TOP_LABEL


class PerformanceAnalyzer:
    """Benchmark search algorithms and evaluate maze complexity."""

    def __init__(self, path_finder=None):
        self.path_finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Benchmark several algorithms on the same maze.

        Args:
            maze_matrix: 2D maze matrix.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: List of algorithm names (default dfs, bfs, astar).
            iterations: Number of timed repetitions per algorithm (>= 1).

        Returns:
            dict: success, error, algorithms (per-algorithm statistics including
            time, explored nodes, path length, peak memory and complexity
            notes), comparison, recommendations (list[str]) and report (str).
        """
        try:
            maze = ensure_maze_array(maze_matrix)
            start = normalize_point(start_point, "start point")
            end = normalize_point(end_point, "end point")
            names = self._normalize_algorithms(algorithms)
            iterations = self._check_iterations(iterations)
        except ValueError as exc:
            return self._failure(str(exc))

        results = {}
        for name in names:
            results[name] = self._benchmark(name, maze, start, end, iterations)

        comparison = self._compare(results)
        recommendations = self._recommend(results, comparison)
        report = self._format_report(maze, start, end, iterations, results, comparison, recommendations)
        return {
            "success": True,
            "error": None,
            "maze_shape": list(maze.shape),
            "start_point": list(start),
            "end_point": list(end),
            "iterations": iterations,
            "algorithms": results,
            "comparison": comparison,
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the structural complexity of a maze.

        Score = path_length + 2 * branch_points + 2 * dead_ends, so larger
        and more intricate mazes receive higher scores.

        Returns:
            dict: success, error, complexity_score, difficulty, path_length,
            branch_points, dead_ends, statistics (detailed information).
        """
        try:
            maze = ensure_maze_array(maze_matrix)
            open_mask = maze == 0
            if not open_mask.any():
                raise ValueError("maze contains no path cells (value 0)")
            positions = np.argwhere(open_mask)
            if start_point is None:
                start = tuple(int(v) for v in positions[0])
            else:
                start = normalize_point(start_point, "start point")
            if end_point is None:
                end = tuple(int(v) for v in positions[-1])
            else:
                end = normalize_point(end_point, "end point")
        except ValueError as exc:
            return {"success": False, "error": str(exc), "complexity_score": None,
                    "difficulty": None, "path_length": None, "branch_points": None,
                    "dead_ends": None, "statistics": {}}

        padded = np.pad(open_mask.astype(np.int32), 1, mode="constant")
        neighbor_count = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                          + padded[1:-1, :-2] + padded[1:-1, 2:])
        degree = neighbor_count * open_mask
        branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

        solution = self.path_finder.solve("bfs", maze, start, end)
        reachable = bool(solution["found_solution"]) if solution["success"] else False
        path_length = int(solution["path_length"]) if reachable else 0

        score = float(path_length + 2 * branch_points + 2 * dead_ends)
        difficulty = _difficulty_label(score)
        rows, cols = maze.shape
        open_cells = int(open_mask.sum())
        total = rows * cols
        stats = {
            "rows": rows,
            "cols": cols,
            "total_cells": total,
            "open_cells": open_cells,
            "wall_cells": total - open_cells,
            "open_ratio": round(open_cells / total, 4),
            "start_point": list(start),
            "end_point": list(end),
            "reachable": reachable,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
        }
        return {
            "success": True,
            "error": None,
            "complexity_score": round(score, 2),
            "difficulty": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": stats,
        }

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "maze_shape": None,
            "start_point": None,
            "end_point": None,
            "iterations": 0,
            "algorithms": {},
            "comparison": {},
            "recommendations": [],
            "report": "",
        }

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            algorithms = DEFAULT_COMPARE_ALGORITHMS
        if isinstance(algorithms, (str, bytes)) or not isinstance(algorithms, Iterable):
            raise ValueError("algorithms must be a list such as ['dfs', 'bfs', 'astar']")
        names = []
        for item in algorithms:
            name = normalize_algorithm_name(item)
            if name not in ALGORITHM_PROFILES:
                raise ValueError(f"unsupported algorithm '{item}'; choose from dfs, bfs, astar")
            if name not in names:
                names.append(name)
        if not names:
            raise ValueError("at least one algorithm must be specified")
        return names

    @staticmethod
    def _check_iterations(iterations):
        if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)):
            raise ValueError(f"iterations must be an integer, got {iterations!r}")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    def _benchmark(self, name, maze, start, end, iterations):
        profile = ALGORITHM_PROFILES[name]
        times = []
        explored = []
        lengths = []
        found_all = True
        for _ in range(iterations):
            res = self.path_finder.solve(name, maze, start, end)
            if not res["success"]:
                return {"success": False, "error": res["error"], "label": profile["label"]}
            times.append(res["search_time"] * 1000.0)
            explored.append(res["explored_nodes_count"])
            lengths.append(res["path_length"])
            found_all = found_all and res["found_solution"]
        peak = self._peak_memory(name, maze, start, end)
        return {
            "success": True,
            "error": None,
            "label": profile["label"],
            "found_solution": found_all,
            "path_length": lengths[-1],
            "explored_nodes_mean": statistics.mean(explored),
            "explored_nodes": explored[-1],
            "time_ms_mean": statistics.mean(times),
            "time_ms_min": min(times),
            "time_ms_max": max(times),
            "time_ms_stdev": statistics.pstdev(times) if len(times) > 1 else 0.0,
            "peak_memory_bytes": peak,
            "time_complexity": profile["time_complexity"],
            "space_complexity": profile["space_complexity"],
            "characteristics": profile["characteristics"],
        }

    def _peak_memory(self, name, maze, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            self.path_finder.solve(name, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _compare(results):
        found = {n: r for n, r in results.items() if r["success"] and r["found_solution"]}
        if not found:
            return {"found_algorithms": [], "message": "no algorithm found a path"}
        shortest = min(r["path_length"] for r in found.values())
        return {
            "found_algorithms": list(found),
            "shortest_path_length": shortest,
            "optimal_algorithms": [n for n, r in found.items() if r["path_length"] == shortest],
            "fastest": min(found, key=lambda n: found[n]["time_ms_mean"]),
            "least_explored": min(found, key=lambda n: found[n]["explored_nodes_mean"]),
            "lowest_memory": min(found, key=lambda n: found[n]["peak_memory_bytes"]),
            "explored_nodes": {n: r["explored_nodes_mean"] for n, r in found.items()},
            "path_lengths": {n: r["path_length"] for n, r in found.items()},
            "time_ms": {n: r["time_ms_mean"] for n, r in found.items()},
            "peak_memory_bytes": {n: r["peak_memory_bytes"] for n, r in found.items()},
        }

    @staticmethod
    def _recommend(results, comparison):
        found = {n: r for n, r in results.items() if r["success"] and r["found_solution"]}
        if not found:
            return ["No algorithm found a path between the given start and end points; "
                    "verify that both points are open and connected."]
        recs = []
        shortest = comparison["shortest_path_length"]
        for name, res in found.items():
            if name in comparison["optimal_algorithms"]:
                continue
            detour = (res["path_length"] - shortest) / shortest * 100.0 if shortest else 0.0
            recs.append(
                f"{res['label']} returned a path {detour:.1f}% longer than the shortest path "
                f"({res['path_length']} vs {shortest} cells); use it only when any valid route "
                f"is acceptable and memory is the main constraint."
            )
        optimal_labels = [found[n]["label"] for n in comparison["optimal_algorithms"]]
        recs.append(
            f"{', '.join(optimal_labels)} produced the shortest path ({shortest} cells); "
            f"use BFS or A* when the shortest path is required."
        )
        fastest = found[comparison["fastest"]]
        recs.append(
            f"{fastest['label']} had the lowest mean search time "
            f"({fastest['time_ms_mean']:.3f} ms) on this maze."
        )
        if "bfs" in found and "astar" in found:
            bfs_explored = found["bfs"]["explored_nodes_mean"]
            astar_explored = found["astar"]["explored_nodes_mean"]
            ratio = astar_explored / bfs_explored if bfs_explored > 0 else 1.0
            if ratio <= 0.5:
                recs.append(
                    f"A* expanded only {ratio:.0%} of the nodes BFS expanded while keeping the "
                    f"optimal length; prefer A* for large or complex mazes."
                )
            elif ratio < 1.0:
                recs.append(
                    f"A* expanded {ratio:.0%} of the nodes BFS expanded; A* is a good default "
                    f"for larger mazes."
                )
            else:
                recs.append(
                    f"On this maze A* did not reduce exploration compared with BFS ({ratio:.0%}); "
                    f"for small or open mazes BFS is simple and equally optimal."
                )
        low_mem = found[comparison["lowest_memory"]]
        recs.append(
            f"{low_mem['label']} had the lowest peak memory ({low_mem['peak_memory_bytes']} bytes); "
            f"it is the preferred choice when memory is constrained."
        )
        return recs

    @staticmethod
    def _format_report(maze, start, end, iterations, results, comparison, recommendations):
        lines = [
            "Algorithm performance comparison",
            f"Maze shape: {maze.shape[0]} x {maze.shape[1]}",
            f"Start: {list(start)}  End: {list(end)}  Iterations: {iterations}",
            "",
        ]
        for name, res in results.items():
            if not res["success"]:
                lines.append(f"[{name}] failed: {res['error']}")
                continue
            lines.append(
                f"[{res['label']}] found={res['found_solution']} path_length={res['path_length']} "
                f"explored_mean={res['explored_nodes_mean']:.1f} "
                f"time_mean={res['time_ms_mean']:.3f} ms "
                f"(min={res['time_ms_min']:.3f}, max={res['time_ms_max']:.3f}, "
                f"stdev={res['time_ms_stdev']:.3f}) peak_memory={res['peak_memory_bytes']} bytes"
            )
            lines.append(f"    time complexity: {res['time_complexity']}; "
                         f"space complexity: {res['space_complexity']}")
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {text}" for text in recommendations)
        return "\n".join(lines)
