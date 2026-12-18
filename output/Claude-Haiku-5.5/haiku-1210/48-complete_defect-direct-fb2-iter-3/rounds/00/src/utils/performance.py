"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from algorithms.common import (
    Coord,
    open_neighbors,
    parse_point,
    point_to_list,
    reachable_distances,
)
from config import (
    COMPLEXITY_REFERENCE_RATIO,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    MAX_ITERATIONS,
    OPEN_VALUE,
    SOLVER_ALGORITHMS,
)
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self) -> None:
        self._validator = MazeValidator()
        self._path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Optional[Sequence[str]] = None,
                           iterations: int = DEFAULT_ITERATIONS) -> Dict[str, Any]:
        """Run several pathfinding algorithms repeatedly and compare them.

        Args:
            maze_matrix: Maze matrix (0 open, 1 wall).
            start_point: Start coordinate [row, column].
            end_point: End coordinate [row, column].
            algorithms: Names from ``("dfs", "bfs", "astar")``; defaults to all.
            iterations: Number of timed runs per algorithm (>= 1).

        Returns:
            Dictionary with ``success``, ``error``, per-algorithm ``results``
            (timing statistics, explored node count, path length), a
            ``comparison`` summary, and ``recommendations`` (list of str).
        """
        if algorithms is None:
            algorithms = list(SOLVER_ALGORITHMS)
        elif isinstance(algorithms, str):
            algorithms = [algorithms]

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            return self._failure("iterations must be an integer")
        iterations = int(iterations)
        if iterations < 1 or iterations > MAX_ITERATIONS:
            return self._failure(f"iterations must be between 1 and {MAX_ITERATIONS}")

        names: List[str] = []
        for algorithm in algorithms:
            key = str(algorithm).lower()
            if key not in SOLVER_ALGORITHMS:
                return self._failure(
                    f"unsupported algorithm {algorithm!r}; choose from {list(SOLVER_ALGORITHMS)}"
                )
            if key not in names:
                names.append(key)
        if not names:
            return self._failure("at least one algorithm must be provided")

        matrix, errors = self._validator.check_matrix(maze_matrix)
        if errors:
            return self._failure("invalid maze matrix: " + "; ".join(errors))
        try:
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))
        report = self._validator.validate(matrix, start, end)
        if not report["valid"]:
            return self._failure(report["error_message"])

        results: Dict[str, Dict[str, Any]] = {}
        for name in names:
            runs = [self._path_finder.solve(name, matrix, start, end) for _ in range(iterations)]
            failed = [run["error"] for run in runs if not run["success"]]
            if failed:
                return self._failure(f"algorithm {name} failed: {failed[0]}")
            times = [run["search_time"] for run in runs]
            last = runs[-1]
            results[name] = {
                "found_solution": all(run["found_solution"] for run in runs),
                "iterations": iterations,
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
            }

        found = [n for n in names if results[n]["found_solution"]]
        comparison: Dict[str, Any] = {
            "explored_nodes": {n: results[n]["explored_nodes_count"] for n in names},
            "path_lengths": {n: results[n]["path_length"] for n in names},
            "avg_search_times": {n: results[n]["avg_search_time"] for n in names},
            "fastest_algorithm": None,
            "fewest_explored_algorithm": None,
            "shortest_path_algorithm": None,
        }
        if found:
            comparison["fastest_algorithm"] = min(
                found, key=lambda n: results[n]["avg_search_time"])
            comparison["fewest_explored_algorithm"] = min(
                found, key=lambda n: results[n]["explored_nodes_count"])
            comparison["shortest_path_algorithm"] = min(
                found, key=lambda n: results[n]["path_length"])

        return {
            "success": True,
            "error": None,
            "start_point": point_to_list(start),
            "end_point": point_to_list(end),
            "iterations": iterations,
            "results": results,
            "comparison": comparison,
            "recommendations": self._recommendations(results),
        }

    @staticmethod
    def _recommendations(results: Dict[str, Dict[str, Any]]) -> List[str]:
        recommendations: List[str] = []
        found = [n for n, r in results.items() if r["found_solution"]]
        if not found:
            return ["No algorithm found a path between start and end; "
                    "check that the endpoints are connected."]

        missing = [n for n in results if n not in found]
        if missing:
            recommendations.append(
                "Some algorithms failed to find a path: " + ", ".join(m.upper() for m in missing)
            )

        best_length = min(results[n]["path_length"] for n in found)
        recommendations.append(
            f"Use BFS or A* when the shortest path is required (optimal length {best_length})."
        )
        for name in found:
            length = results[name]["path_length"]
            if length > best_length:
                recommendations.append(
                    f"{name.upper()} returned a path of length {length}, "
                    f"{length - best_length} longer than optimal; avoid it when path quality matters."
                )

        fastest = min(found, key=lambda n: results[n]["avg_search_time"])
        recommendations.append(
            f"{fastest.upper()} had the lowest average search time "
            f"({results[fastest]['avg_search_time']:.6f}s); prefer it for quick queries."
        )

        if "astar" in found and "bfs" in found and results["bfs"]["explored_nodes_count"] > 0:
            ratio = results["astar"]["explored_nodes_count"] / results["bfs"]["explored_nodes_count"]
            if ratio <= 0.8:
                recommendations.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; "
                    "prefer A* for large or complex mazes."
                )
            else:
                recommendations.append(
                    "On this maze A* saves few node expansions over BFS; either is acceptable."
                )
        return recommendations

    def evaluate_complexity(self, maze_matrix: Any, start_point: Any = None,
                            end_point: Any = None) -> Dict[str, Any]:
        """Evaluate the complexity of a maze.

        If ``start_point`` is omitted the first open cell (row-major) is used.
        If ``end_point`` is omitted the open cell farthest from the start is used.

        Complexity score (0-100), with each ratio normalised by
        ``COMPLEXITY_REFERENCE_RATIO`` and capped at 1:
            score = 100 * (0.5 * path_ratio + 0.25 * branch_ratio + 0.25 * dead_end_ratio)
        where ``path_ratio`` = path length / open cells, ``branch_ratio`` =
        branch points / open cells and ``dead_end_ratio`` = dead ends / open cells.

        Difficulty: score < 25 easy, < 50 medium, < 75 hard, otherwise expert.

        Returns:
            Dictionary with ``success``, ``error``, ``complexity_score``,
            ``difficulty`` and ``statistics`` (path_length, branch_points,
            dead_ends, open_cells, start_point, end_point).
        """
        matrix, errors = self._validator.check_matrix(maze_matrix)
        if errors:
            return self._failure("invalid maze matrix: " + "; ".join(errors))
        if not self._validator.has_open_cells(matrix):
            return self._failure("maze contains no open cells")
        if not self._validator.is_connected(matrix):
            return self._failure("open cells are disconnected; complexity cannot be evaluated")

        start, end, point_errors = self._validator.resolve_points(matrix, start_point, end_point)
        if point_errors:
            return self._failure("; ".join(point_errors))

        open_coords = np.argwhere(matrix == OPEN_VALUE)
        if start is None:
            start = (int(open_coords[0][0]), int(open_coords[0][1]))
        distances = reachable_distances(matrix, start)
        if end is None:
            end = max(distances.items(), key=lambda kv: kv[1])[0]
        elif end not in distances:
            return self._failure("end_point is not reachable from start_point")

        path_length = distances[end] + 1
        open_count = int(len(open_coords))
        branch_points, dead_ends = self._count_junctions(matrix, open_coords)

        path_ratio = path_length / open_count
        branch_ratio = branch_points / open_count
        dead_ratio = dead_ends / open_count
        score = 100.0 * (
            0.5 * min(1.0, path_ratio / COMPLEXITY_REFERENCE_RATIO)
            + 0.25 * min(1.0, branch_ratio / COMPLEXITY_REFERENCE_RATIO)
            + 0.25 * min(1.0, dead_ratio / COMPLEXITY_REFERENCE_RATIO)
        )
        score = round(score, 2)

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": self._difficulty(score),
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "start_point": point_to_list(start),
                "end_point": point_to_list(end),
            },
        }

    @staticmethod
    def _count_junctions(matrix: np.ndarray, open_coords: np.ndarray):
        branch_points = 0
        dead_ends = 0
        for row, col in open_coords:
            degree = len(open_neighbors(matrix, (int(row), int(col))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1
        return branch_points, dead_ends

    @staticmethod
    def _difficulty(score: float) -> str:
        for limit, label in DIFFICULTY_THRESHOLDS:
            if score < limit:
                return label
        return "expert"

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {"success": False, "error": message, "recommendations": []}
