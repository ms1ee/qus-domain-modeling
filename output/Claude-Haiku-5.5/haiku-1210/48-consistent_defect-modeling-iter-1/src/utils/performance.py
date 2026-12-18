"""Performance comparison and maze complexity evaluation."""

from __future__ import annotations

import statistics
import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.base_solver import validate_inputs
from algorithms.bfs_solver import BFSSolver
from path_finder import PathFinder, normalize_algorithm_name

ALGORITHM_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}


def _error(message: str) -> Dict[str, Any]:
    return {"success": False, "error": message, "recommendations": []}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms on a maze over several iterations."""

    DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self, iterations: int = 5) -> None:
        self.iterations = iterations
        self.path_finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=None,
    ) -> Dict[str, Any]:
        """Run each algorithm repeatedly and build a comparison report.

        Returns:
            dict with success, error, iterations, time_statistics (seconds),
            explored_node_comparison, path_length_comparison,
            space_complexity (peak bytes via tracemalloc) and recommendations.
        """
        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
            return _error("iterations must be a positive integer")

        requested = list(algorithms) if algorithms else list(self.DEFAULT_ALGORITHMS)
        keys: List[str] = []
        for name in requested:
            key = normalize_algorithm_name(name)
            if key is None:
                return _error(f"unsupported algorithm {name!r}")
            if key not in keys:
                keys.append(key)

        error, _, _ = validate_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            return _error(error)

        time_statistics: Dict[str, Dict[str, float]] = {}
        explored_comparison: Dict[str, Dict[str, float]] = {}
        path_comparison: Dict[str, Dict[str, Any]] = {}
        space_complexity: Dict[str, Dict[str, int]] = {}
        summary: Dict[str, Dict[str, Any]] = {}

        for key in keys:
            times: List[float] = []
            explored: List[int] = []
            last: Dict[str, Any] = {}
            for _ in range(runs):
                last = self.path_finder.solve(key, maze_matrix, start_point, end_point)
                times.append(last["search_time"])
                explored.append(last["explored_nodes_count"])

            was_tracing = tracemalloc.is_tracing()
            if not was_tracing:
                tracemalloc.start()
            tracemalloc.reset_peak()
            self.path_finder.solve(key, maze_matrix, start_point, end_point)
            _, peak = tracemalloc.get_traced_memory()
            if not was_tracing:
                tracemalloc.stop()

            label = ALGORITHM_LABELS[key]
            mean_time = statistics.fmean(times)
            mean_explored = statistics.fmean(explored)
            time_statistics[label] = {
                "mean_s": mean_time,
                "min_s": min(times),
                "max_s": max(times),
                "std_s": statistics.pstdev(times) if len(times) > 1 else 0.0,
            }
            explored_comparison[label] = {
                "mean": mean_explored,
                "min": min(explored),
                "max": max(explored),
            }
            path_comparison[label] = {
                "found_solution": bool(last.get("found_solution")),
                "path_length": int(last.get("path_length", 0)),
            }
            space_complexity[label] = {"peak_memory_bytes": int(peak)}
            summary[label] = {
                "found_solution": bool(last.get("found_solution")),
                "path_length": int(last.get("path_length", 0)),
                "mean_time": mean_time,
                "mean_explored": mean_explored,
                "peak_memory": int(peak),
            }

        return {
            "success": True,
            "error": None,
            "iterations": runs,
            "time_statistics": time_statistics,
            "explored_node_comparison": explored_comparison,
            "path_length_comparison": path_comparison,
            "space_complexity": space_complexity,
            "recommendations": _build_recommendations(summary),
        }


def _build_recommendations(summary: Dict[str, Dict[str, Any]]) -> List[str]:
    """Derive algorithm recommendations from measured performance data."""
    found = {label: data for label, data in summary.items() if data["found_solution"]}
    if not found:
        return [
            "No algorithm found a path between the start and end points; "
            "check that the points are connected."
        ]

    recommendations: List[str] = []
    fastest = min(found, key=lambda label: found[label]["mean_time"])
    recommendations.append(
        f"Fastest on this maze: {fastest} ({found[fastest]['mean_time'] * 1000:.3f} ms mean). "
        "Prefer it when speed matters more than path optimality."
    )

    shortest = min(data["path_length"] for data in found.values())
    optimal = [label for label, data in found.items() if data["path_length"] == shortest]
    recommendations.append(
        f"Shortest path length is {shortest}, found by {', '.join(optimal)}. "
        "BFS and A* guarantee optimal paths; BFS suits multi-path mazes, "
        "A* suits larger mazes where exploration cost matters."
    )

    if "DFS" in found and found["DFS"]["path_length"] > shortest:
        recommendations.append(
            f"DFS returned a walk of length {found['DFS']['path_length']}, longer than the optimum "
            f"{shortest}; DFS trades optimality for low memory use and suits single-path scenarios."
        )

    fewest = min(found, key=lambda label: found[label]["mean_explored"])
    recommendations.append(
        f"{fewest} explored the fewest nodes on average ({found[fewest]['mean_explored']:.0f})."
    )

    if "A*" in found and "BFS" in found and found["BFS"]["mean_explored"] > 0:
        ratio = found["A*"]["mean_explored"] / found["BFS"]["mean_explored"]
        if ratio < 0.5:
            recommendations.append(
                f"A* explored {ratio:.0%} of the nodes BFS explored; A* is recommended for complex mazes."
            )
        elif ratio < 0.8:
            recommendations.append(
                f"A* explored {ratio:.0%} of the nodes BFS explored; A* offers a moderate advantage here."
            )
        else:
            recommendations.append(
                f"A* explored {ratio:.0%} of the nodes BFS explored; BFS is an equally simple choice for this maze."
            )

    lowest_memory = min(summary, key=lambda label: summary[label]["peak_memory"])
    recommendations.append(
        f"Lowest peak memory: {lowest_memory} ({summary[lowest_memory]['peak_memory']} bytes)."
    )
    return recommendations


class ComplexityEvaluator:
    """Assess maze complexity from its shortest path and structure."""

    DIFFICULTY_THRESHOLDS = ((25.0, "Hard"), (15.0, "Medium"), (0.0, "Easy"))

    def evaluate(self, maze_matrix, start_point: Optional[Any] = None, end_point: Optional[Any] = None) -> Dict[str, Any]:
        """Compute complexity score, path length, branch points and dead ends.

        Score = 100 * path_length / open_cells; branch points and dead ends are
        reported as statistics and are not part of the score.
        """
        if not isinstance(maze_matrix, np.ndarray):
            return self._failure("maze_matrix must be a numpy.ndarray")
        if maze_matrix.size == 0 or maze_matrix.ndim != 2:
            return self._failure("maze_matrix must be a non-empty 2-dimensional matrix")
        if not np.issubdtype(maze_matrix.dtype, np.integer):
            return self._failure("maze_matrix must have an integer dtype")

        mask = maze_matrix == 0
        open_cells = int(np.count_nonzero(mask))
        if open_cells == 0:
            return self._failure("maze has no passage cells")

        open_points = np.argwhere(mask)
        if start_point is None:
            start_point = [int(open_points[0][0]), int(open_points[0][1])]
        if end_point is None:
            end_point = [int(open_points[-1][0]), int(open_points[-1][1])]
        error, start, end = validate_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            return self._failure(error)

        solved = BFSSolver().solve(maze_matrix, list(start), list(end))
        branch_points, dead_ends = _count_junctions(mask)
        base = {
            "path_length": int(solved.path_length),
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_cells,
            "rows": int(maze_matrix.shape[0]),
            "cols": int(maze_matrix.shape[1]),
            "start_point": list(start),
            "end_point": list(end),
            "error": None,
        }
        if not solved.found_solution:
            base.update({"complexity_score": 0.0, "difficulty_level": "Unsolvable"})
            return base

        score = 100.0 * solved.path_length / open_cells
        base["complexity_score"] = round(score, 2)
        base["difficulty_level"] = self._difficulty(score)
        return base

    def _difficulty(self, score: float) -> str:
        for threshold, label in self.DIFFICULTY_THRESHOLDS:
            if score >= threshold:
                return label
        return "Easy"

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": "Unknown",
            "error": message,
        }


def _count_junctions(mask: np.ndarray):
    """Return (branch_points, dead_ends) counted over passage cells."""
    padded = np.pad(mask, 1, constant_values=False).astype(np.int32)
    neighbors = (
        padded[:-2, 1:-1]
        + padded[2:, 1:-1]
        + padded[1:-1, :-2]
        + padded[1:-1, 2:]
    )
    branch_points = int(np.count_nonzero(mask & (neighbors >= 3)))
    dead_ends = int(np.count_nonzero(mask & (neighbors == 1)))
    return branch_points, dead_ends
