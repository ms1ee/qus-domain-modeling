"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

import statistics
import tracemalloc
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from path_finder import PathFinder
from utils.grid import bfs_distances, coerce_binary_maze, is_integer, open_neighbors

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")
DISPLAY_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}
ALGORITHM_ALIASES = {"a*": "astar", "a_star": "astar"}
SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case for stack, visited map and parent map",
    "bfs": "O(V) for queue, visited map and parent map (frontier can be wide)",
    "astar": "O(V) for open priority queue, closed set, g-cost and parent maps",
}
DIFFICULTY_THRESHOLDS = ((8.0, "Easy"), (20.0, "Medium"), (40.0, "Hard"))


def _normalize_algorithms(algorithms) -> List[str]:
    if isinstance(algorithms, str):
        algorithms = [algorithms]
    if not isinstance(algorithms, (list, tuple)):
        raise ValueError("algorithms must be a list such as ['dfs', 'bfs', 'astar']")
    names: List[str] = []
    for item in algorithms:
        if not isinstance(item, str):
            raise ValueError(f"algorithm names must be strings, got {type(item).__name__}")
        key = item.strip().lower()
        key = ALGORITHM_ALIASES.get(key, key)
        if key not in SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"Unsupported algorithm '{item}'. Supported: {', '.join(SUPPORTED_ALGORITHMS)}"
            )
        if key not in names:
            names.append(key)
    if not names:
        raise ValueError("algorithms must contain at least one algorithm")
    return names


def _join_names(names: List[str]) -> str:
    return ", ".join(DISPLAY_NAMES[n] for n in names)


def _peak_memory(finder: PathFinder, name: str, maze, start, end) -> int:
    """Peak Python-allocated memory (bytes) during one search."""
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    tracemalloc.reset_peak()
    try:
        finder.solve(name, maze, start, end)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        if not was_tracing:
            tracemalloc.stop()
    return int(peak)


class PerformanceAnalyzer:
    """Runs several pathfinding algorithms repeatedly and builds a report."""

    def __init__(self) -> None:
        self.iterations: int = 0
        self.algorithms: List[str] = []

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations) -> Dict[str, Any]:
        """Compare pathfinding algorithms on one maze.

        Args:
            maze_matrix: uint8 maze matrix (0 path, 1 wall).
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of "dfs", "bfs", "astar".
            iterations: number of timed runs per algorithm (>= 1).

        Returns:
            dict with keys: success, error, algorithms, iterations,
            time_statistics, explored_nodes_comparison, path_length_comparison,
            space_complexity, recommendations (list of str).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }
        try:
            names = _normalize_algorithms(algorithms)
            if not is_integer(iterations) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            runs_per_algorithm = int(iterations)
            maze = coerce_binary_maze(maze_matrix)

            finder = PathFinder()
            summary: Dict[str, Dict[str, Any]] = {}
            for name in names:
                times: List[float] = []
                explored: List[int] = []
                first = None
                for _ in range(runs_per_algorithm):
                    run = finder.solve(name, maze, start_point, end_point)
                    if run["error"]:
                        raise ValueError(run["error"])
                    times.append(float(run["search_time"]))
                    explored.append(int(run["explored_nodes_count"]))
                    if first is None:
                        first = run
                peak = _peak_memory(finder, name, maze, start_point, end_point)

                summary[name] = {
                    "found": bool(first["found_solution"]),
                    "path_length": int(first["path_length"]),
                    "mean_time": statistics.fmean(times),
                    "mean_explored": statistics.fmean(explored),
                    "peak_memory": peak,
                }
                report["time_statistics"][name] = {
                    "mean_s": statistics.fmean(times),
                    "median_s": statistics.median(times),
                    "min_s": min(times),
                    "max_s": max(times),
                    "stdev_s": statistics.stdev(times) if len(times) > 1 else 0.0,
                }
                report["explored_nodes_comparison"][name] = {
                    "mean": statistics.fmean(explored),
                    "min": min(explored),
                    "max": max(explored),
                    "relative_to_bfs": None,
                }
                report["path_length_comparison"][name] = {
                    "path_length": int(first["path_length"]),
                    "found_solution": bool(first["found_solution"]),
                    "is_optimal": None,
                }
                report["space_complexity"][name] = {
                    "theoretical": SPACE_COMPLEXITY[name],
                    "peak_memory_bytes": peak,
                }

            found_names = [n for n in names if summary[n]["found"]]
            shortest = min((summary[n]["path_length"] for n in found_names), default=None)
            for n in names:
                entry = report["path_length_comparison"][n]
                entry["is_optimal"] = bool(
                    summary[n]["found"] and shortest is not None and summary[n]["path_length"] == shortest
                )
            if "bfs" in summary and summary["bfs"]["mean_explored"] > 0:
                base = summary["bfs"]["mean_explored"]
                for n in names:
                    report["explored_nodes_comparison"][n]["relative_to_bfs"] = (
                        summary[n]["mean_explored"] / base
                    )

            report["recommendations"] = self._build_recommendations(names, summary)
            report["algorithms"] = names
            report["iterations"] = runs_per_algorithm
            self.algorithms = names
            self.iterations = runs_per_algorithm
            report["success"] = True
        except (ValueError, TypeError) as exc:
            report["error"] = str(exc)
        except Exception as exc:  # keep the program alive on unexpected failures
            report["error"] = f"Unexpected error during comparison: {exc}"
        return report

    @staticmethod
    def _build_recommendations(names: List[str], summary: Dict[str, Dict[str, Any]]) -> List[str]:
        recs: List[str] = []
        found = [n for n in names if summary[n]["found"]]
        for n in names:
            if not summary[n]["found"]:
                recs.append(f"{DISPLAY_NAMES[n]} found no path between start and end.")
        if not found:
            recs.append(
                "No tested algorithm found a path. Check that start and end are open cells "
                "in the same connected region."
            )
            return recs

        shortest = min(summary[n]["path_length"] for n in found)
        optimal = [n for n in found if summary[n]["path_length"] == shortest]
        recs.append(
            f"Shortest path length on this maze is {shortest}; returned by: {_join_names(optimal)}."
        )
        if "bfs" in optimal or "astar" in optimal:
            recs.append(
                "BFS and A* guarantee the shortest path: choose BFS for simple multi-path "
                "mazes, and A* for large or complex mazes where it explores fewer nodes."
            )
        for n in found:
            if n not in optimal:
                length = summary[n]["path_length"]
                extra = (length - shortest) / shortest * 100.0
                recs.append(
                    f"{DISPLAY_NAMES[n]} returned a path of length {length}, {extra:.0f}% longer "
                    f"than optimal; use it only when any valid path is acceptable (single-path "
                    f"scenarios, low memory)."
                )

        fastest = min(found, key=lambda n: summary[n]["mean_time"])
        recs.append(
            f"Fastest mean search time: {DISPLAY_NAMES[fastest]} "
            f"({summary[fastest]['mean_time'] * 1000:.3f} ms)."
        )
        fewest = min(found, key=lambda n: summary[n]["mean_explored"])
        recs.append(
            f"Fewest nodes explored: {DISPLAY_NAMES[fewest]} "
            f"({summary[fewest]['mean_explored']:.1f} nodes on average)."
        )

        if "astar" in found and "bfs" in found and summary["bfs"]["mean_explored"] > 0:
            ratio = summary["astar"]["mean_explored"] / summary["bfs"]["mean_explored"]
            pct = ratio * 100.0
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {pct:.0f}% of the nodes BFS explored while keeping the optimal "
                    f"length; A* is recommended for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {pct:.0f}% of BFS's nodes on this maze; the saving is modest, "
                    f"so BFS is adequate for small mazes."
                )

        lowest_memory = min(names, key=lambda n: summary[n]["peak_memory"])
        recs.append(
            f"Lowest peak memory: {DISPLAY_NAMES[lowest_memory]} "
            f"({summary[lowest_memory]['peak_memory']} bytes)."
        )
        return recs


@dataclass
class ComplexityReport:
    """Complexity assessment of a maze."""

    complexity_score: float
    path_length: int
    branch_points: int
    dead_ends: int
    difficulty_level: str
    rows: int
    cols: int
    open_cells: int
    start_point: List[int]
    end_point: List[int]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _difficulty_level(score: float) -> str:
    for threshold, label in DIFFICULTY_THRESHOLDS:
        if score < threshold:
            return label
    return "Expert"


class ComplexityEvaluator:
    """Scores maze complexity from path length, branch points and dead ends.

    Score = 0.6 * path_length + 0.2 * branch_points + 0.2 * dead_ends, where
    path_length is the shortest path from the first open cell to the farthest
    reachable cell. Larger mazes with longer solution paths score higher.
    """

    def __init__(self, maze_matrix=None) -> None:
        self.maze_matrix = maze_matrix

    def evaluate(self, maze_matrix=None) -> Dict[str, Any]:
        """Evaluate the maze.

        Returns:
            dict with keys: success, error, complexity_score, path_length,
            branch_points, dead_ends, difficulty_level, rows, cols, open_cells,
            start_point, end_point.
        """
        matrix = maze_matrix if maze_matrix is not None else self.maze_matrix
        try:
            maze = coerce_binary_maze(matrix)
            open_mask = maze == 0
            open_cells = int(np.count_nonzero(open_mask))
            if open_cells == 0:
                raise ValueError("maze contains no path cells (value 0)")

            branch_points = 0
            dead_ends = 0
            coords = np.argwhere(open_mask)
            for r, c in coords:
                degree = len(open_neighbors(open_mask, int(r), int(c)))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            start: Tuple[int, int] = (int(coords[0][0]), int(coords[0][1]))
            dist = bfs_distances(open_mask, start)
            flat = int(np.argmax(dist))
            end_r, end_c = np.unravel_index(flat, dist.shape)
            path_length = int(dist.max())

            score = round(path_length * 0.6 + branch_points * 0.2 + dead_ends * 0.2, 2)
            report = ComplexityReport(
                complexity_score=float(score),
                path_length=path_length,
                branch_points=branch_points,
                dead_ends=dead_ends,
                difficulty_level=_difficulty_level(score),
                rows=int(maze.shape[0]),
                cols=int(maze.shape[1]),
                open_cells=open_cells,
                start_point=[start[0], start[1]],
                end_point=[int(end_r), int(end_c)],
            )
            result = report.to_dict()
            result.update(success=True, error=None)
            return result
        except (ValueError, TypeError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_points": 0,
                "dead_ends": 0,
                "difficulty_level": "Unknown",
                "rows": 0,
                "cols": 0,
                "open_cells": 0,
                "start_point": [],
                "end_point": [],
            }
