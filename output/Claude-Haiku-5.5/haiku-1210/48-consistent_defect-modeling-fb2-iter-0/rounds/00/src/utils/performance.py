"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

import statistics
import tracemalloc
from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from algorithms.grid_utils import (
    PATH_VALUE,
    check_point_in_bounds,
    iter_neighbors,
    parse_point,
    to_maze_array,
    validate_binary_matrix,
)
from path_finder import PathFinder, normalize_algorithm_name

ALGORITHM_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}
SPACE_COMPLEXITY_NOTES = {
    "dfs": "O(V) worst case; the stack holds the current frontier, usually light",
    "bfs": "O(V) queue plus parent map; the frontier can be large in open mazes",
    "astar": "O(V log V) open heap plus g-score map; the heap adds overhead",
}


def _summary(values: Sequence[float]) -> Dict[str, float]:
    if not values:
        return {"mean": 0.0, "min": 0.0, "max": 0.0, "std": 0.0}
    return {
        "mean": float(statistics.fmean(values)),
        "min": float(min(values)),
        "max": float(max(values)),
        "std": float(statistics.pstdev(values)),
    }


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on a maze and produces recommendations."""

    DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self, iterations: int = 5) -> None:
        self.iterations = iterations

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Optional[Sequence[str]] = None,
                           iterations: Optional[int] = None) -> Dict[str, Any]:
        """Run each algorithm repeatedly and build a comparison report.

        Returns:
            Dict with success, error, algorithms, iterations, time_statistics,
            explored_node_comparison, path_length_comparison, space_complexity,
            report_text and recommendations.
        """
        try:
            arr = to_maze_array(maze_matrix)
            validate_binary_matrix(arr)
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
            check_point_in_bounds(start, arr.shape, "start_point")
            check_point_in_bounds(end, arr.shape, "end_point")
            names = self._resolve_algorithms(algorithms)
            count = self._resolve_iterations(iterations)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        finder = PathFinder()
        stats: Dict[str, Dict[str, Any]] = {}
        for name in names:
            times: List[float] = []
            explored: List[int] = []
            lengths: List[int] = []
            found_flags: List[bool] = []
            for _ in range(count):
                res = finder.solve(name, arr, start, end)
                if res["error"]:
                    return self._failure(res["error"])
                times.append(res["search_time"])
                explored.append(res["explored_nodes_count"])
                lengths.append(res["path_length"])
                found_flags.append(res["found_solution"])
            peak = self._peak_memory(finder, name, arr, start, end)
            stats[name] = {
                "time": _summary(times),
                "explored": _summary(explored),
                "length": _summary(lengths),
                "found_rate": sum(found_flags) / len(found_flags),
                "peak_memory_bytes": peak,
            }

        recommendations = self._recommend(names, stats)
        report_text = self._format_report(names, stats, count)
        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "iterations": count,
            "time_statistics": {n: stats[n]["time"] for n in names},
            "explored_node_comparison": {n: stats[n]["explored"] for n in names},
            "path_length_comparison": {n: stats[n]["length"] for n in names},
            "space_complexity": {
                n: {
                    "peak_memory_bytes": stats[n]["peak_memory_bytes"],
                    "grid_cells": int(arr.size),
                    "note": SPACE_COMPLEXITY_NOTES.get(n, ""),
                }
                for n in names
            },
            "report_text": report_text,
            "recommendations": recommendations,
        }

    def _resolve_algorithms(self, algorithms: Any) -> List[str]:
        if algorithms is None:
            items = list(self.DEFAULT_ALGORITHMS)
        elif isinstance(algorithms, str):
            items = [algorithms]
        else:
            try:
                items = list(algorithms)
            except TypeError as exc:
                raise TypeError("algorithms must be a list of algorithm names") from exc
        if not items:
            raise ValueError("at least one algorithm must be specified")
        names: List[str] = []
        for item in items:
            name = normalize_algorithm_name(item)
            if name not in names:
                names.append(name)
        return names

    def _resolve_iterations(self, iterations: Any) -> int:
        value = self.iterations if iterations is None else iterations
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 1:
            raise ValueError(f"iterations must be a positive integer, got {value!r}")
        return int(value)

    @staticmethod
    def _peak_memory(finder: PathFinder, name: str, arr: np.ndarray,
                     start: List[int], end: List[int]) -> int:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()
        try:
            finder.solve(name, arr, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _recommend(names: List[str], stats: Dict[str, Dict[str, Any]]) -> List[str]:
        recs: List[str] = []
        found = [n for n in names if stats[n]["found_rate"] > 0]
        unfound = [n for n in names if n not in found]
        for n in unfound:
            recs.append(f"{ALGORITHM_LABELS[n]} did not find a path; check that the start and end points are connected.")
        if not found:
            return recs

        fastest = min(found, key=lambda n: stats[n]["time"]["mean"])
        recs.append(
            f"{ALGORITHM_LABELS[fastest]} had the lowest mean search time "
            f"({stats[fastest]['time']['mean']:.6f} s) on this maze."
        )

        best_len = min(stats[n]["length"]["mean"] for n in found)
        optimal = [n for n in found if stats[n]["length"]["mean"] <= best_len + 1e-9]
        for n in optimal:
            if n in ("bfs", "astar"):
                recs.append(
                    f"{ALGORITHM_LABELS[n]} returns a shortest path (length {best_len:.0f}); use it when "
                    "the shortest route matters, especially in multi-path mazes."
                )
        if "dfs" in found and "dfs" not in optimal:
            recs.append(
                f"DFS path length {stats['dfs']['length']['mean']:.0f} is longer than the optimal "
                f"{best_len:.0f}; choose DFS for low memory use or single-path mazes where any route is acceptable."
            )
        if "bfs" in names and "astar" in names and stats["bfs"]["explored"]["mean"] > 0:
            ratio = stats["astar"]["explored"]["mean"] / stats["bfs"]["explored"]["mean"]
            if ratio < 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored while keeping the optimal "
                    "length; prefer A* for larger or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; the heuristic gives little "
                    "benefit on this small or simple maze, so BFS is sufficient."
                )
        return recs

    @staticmethod
    def _format_report(names: List[str], stats: Dict[str, Dict[str, Any]], count: int) -> str:
        lines = [f"Algorithm performance comparison ({count} iterations)", ""]
        header = f"{'Algorithm':<10}{'Mean time (s)':<16}{'Explored (mean)':<18}{'Path length':<14}{'Found':<8}{'Peak mem (B)':<14}"
        lines.append(header)
        lines.append("-" * len(header))
        for n in names:
            s = stats[n]
            lines.append(
                f"{ALGORITHM_LABELS[n]:<10}{s['time']['mean']:<16.6f}{s['explored']['mean']:<18.1f}"
                f"{s['length']['mean']:<14.1f}{s['found_rate'] * 100:<7.0f}%{s['peak_memory_bytes']:<14}"
            )
        return "\n".join(lines)

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "report_text": "",
            "recommendations": [],
        }


class ComplexityEvaluator:
    """Scores maze complexity from junction and dead-end density.

    Score = 100 * (branch points + dead ends) / open cells. Normalizing by the
    number of open cells keeps the score comparable across maze sizes.
    Path length is the number of cells on the longest shortest path found by a
    double BFS sweep, starting from the first open cell in row-major order.
    """

    evaluation_method = "junction_and_dead_end_density"

    def evaluate(self, maze_matrix: Any) -> Dict[str, Any]:
        """Evaluate a maze; returns a dict with success, error and complexity fields."""
        try:
            arr = to_maze_array(maze_matrix)
            validate_binary_matrix(arr)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        open_mask = arr == PATH_VALUE
        open_count = int(np.count_nonzero(open_mask))
        if open_count == 0:
            return self._failure("maze has no open path cells (value 0)")

        first = np.argwhere(open_mask)[0]
        start = (int(first[0]), int(first[1]))
        distances = self._distances(arr, start)
        end, steps = max(distances.items(), key=lambda item: (item[1], -item[0][0], -item[0][1]))
        path_length = steps + 1

        branch, dead = self._junction_counts(open_mask)
        score = round(100.0 * (branch + dead) / open_count, 2)
        if score < 15:
            difficulty = "Easy"
        elif score < 25:
            difficulty = "Medium"
        else:
            difficulty = "Hard"

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch),
            "dead_ends": int(dead),
            "difficulty_level": difficulty,
            "open_cells": open_count,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "evaluation_method": self.evaluation_method,
        }

    @staticmethod
    def _distances(arr: np.ndarray, start: Tuple[int, int]) -> Dict[Tuple[int, int], int]:
        dist = {start: 0}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for nb in iter_neighbors(node[0], node[1], arr.shape):
                if nb not in dist and arr[nb[0], nb[1]] == PATH_VALUE:
                    dist[nb] = dist[node] + 1
                    queue.append(nb)
        return dist

    @staticmethod
    def _junction_counts(open_mask: np.ndarray) -> Tuple[int, int]:
        padded = np.pad(open_mask.astype(np.int32), 1)
        neighbours = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                      + padded[1:-1, :-2] + padded[1:-1, 2:])
        neighbours = neighbours * open_mask
        branch = int(np.sum(open_mask & (neighbours >= 3)))
        dead = int(np.sum(open_mask & (neighbours == 1)))
        return branch, dead

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": "",
            "open_cells": 0,
            "start_point": None,
            "end_point": None,
            "evaluation_method": ComplexityEvaluator.evaluation_method,
        }
