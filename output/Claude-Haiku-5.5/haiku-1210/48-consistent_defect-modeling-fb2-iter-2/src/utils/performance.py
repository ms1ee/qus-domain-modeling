"""Performance analysis: algorithm comparison and maze complexity evaluation."""
from __future__ import annotations

import statistics
import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.grid_utils import (
    Coord,
    bfs_distances,
    farthest_point,
    in_bounds,
    is_open,
    parse_coordinate,
    passable_neighbors,
    prepare_matrix,
    validate_endpoints,
)
from config import Config
from path_finder import PathFinder

TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V)",
}
SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case (stack and parent map)",
    "bfs": "O(V) (queue and parent map)",
    "astar": "O(V) (open set, g-score and parent map)",
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, iterations: Optional[int] = None, config: Optional[Config] = None) -> None:
        self.config = config if config is not None else Config()
        self.iterations = (
            iterations if iterations is not None else int(self.config.get("benchmark.iterations", 3))
        )
        self.path_finder = PathFinder()

    # ------------------------------------------------------------------
    # Algorithm comparison
    # ------------------------------------------------------------------
    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[List[str]] = None,
        iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Benchmark the requested algorithms and build a comparison report."""
        try:
            matrix = prepare_matrix(maze_matrix)
            start, end = validate_endpoints(matrix, start_point, end_point)
            names = self._normalize_algorithms(algorithms)
            runs = self._normalize_iterations(iterations)
        except ValueError as exc:
            return {
                "success": False,
                "error": str(exc),
                "results": {},
                "time_statistics": {},
                "explored_comparison": {},
                "path_length_comparison": {},
                "space_complexity": {},
                "recommendations": [],
            }

        results: Dict[str, Dict[str, Any]] = {}
        for name in names:
            times: List[float] = []
            last: Dict[str, Any] = {}
            for _ in range(runs):
                last = self.path_finder.solve(name, matrix, start, end)
                times.append(float(last["search_time"]))
            peak = self._measure_peak_memory(name, matrix, start, end)
            results[name] = {
                "found_solution": bool(last["found_solution"]),
                "path_length": int(last["path_length"]),
                "explored_nodes_count": int(last["explored_nodes_count"]),
                "mean_time_s": statistics.fmean(times),
                "min_time_s": min(times),
                "max_time_s": max(times),
                "std_time_s": statistics.pstdev(times) if len(times) > 1 else 0.0,
                "peak_memory_bytes": int(peak),
                "time_complexity": TIME_COMPLEXITY[name],
                "space_complexity": SPACE_COMPLEXITY[name],
                "error": last.get("error"),
            }

        time_statistics = {
            name: {
                "mean_s": r["mean_time_s"],
                "min_s": r["min_time_s"],
                "max_s": r["max_time_s"],
                "std_s": r["std_time_s"],
            }
            for name, r in results.items()
        }
        return {
            "success": True,
            "error": None,
            "iterations": runs,
            "maze_shape": [int(matrix.shape[0]), int(matrix.shape[1])],
            "results": results,
            "time_statistics": time_statistics,
            "explored_comparison": {n: r["explored_nodes_count"] for n, r in results.items()},
            "path_length_comparison": {n: r["path_length"] for n, r in results.items()},
            "space_complexity": {
                n: {"peak_memory_bytes": r["peak_memory_bytes"], "description": r["space_complexity"]}
                for n, r in results.items()
            },
            "recommendations": self._build_recommendations(results),
        }

    def _normalize_algorithms(self, algorithms: Optional[List[str]]) -> List[str]:
        if algorithms is None:
            algorithms = list(self.config.get("search.algorithms", ["dfs", "bfs", "astar"]))
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            raise ValueError("algorithms must be a list of algorithm names")
        names: List[str] = []
        for algorithm in algorithms:
            if not isinstance(algorithm, str) or algorithm.lower() not in PathFinder.SUPPORTED:
                raise ValueError(
                    f"unsupported algorithm {algorithm!r}; choose from {', '.join(PathFinder.SUPPORTED)}"
                )
            names.append(algorithm.lower())
        names = list(dict.fromkeys(names))
        if not names:
            raise ValueError("at least one algorithm is required")
        return names

    def _normalize_iterations(self, iterations: Optional[int]) -> int:
        value = self.iterations if iterations is None else iterations
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError("iterations must be an integer")
        if value < 1:
            raise ValueError("iterations must be at least 1")
        return int(value)

    def _measure_peak_memory(self, name: str, matrix: np.ndarray, start: Coord, end: Coord) -> int:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()
        baseline = tracemalloc.get_traced_memory()[0]
        self.path_finder.solve(name, matrix, start, end)
        peak = tracemalloc.get_traced_memory()[1]
        if not was_tracing:
            tracemalloc.stop()
        return max(0, peak - baseline)

    @staticmethod
    def _build_recommendations(results: Dict[str, Dict[str, Any]]) -> List[str]:
        recommendations: List[str] = []
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return [
                "No algorithm found a path between the start and end points; "
                "check the connectivity of the maze."
            ]

        shortest = min(r["path_length"] for r in found.values())
        optimal = [n for n, r in found.items() if r["path_length"] == shortest]
        recommendations.append(
            f"The shortest path has {shortest} cells and was found by: {', '.join(optimal)}."
        )

        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            excess = (found["dfs"]["path_length"] - shortest) / shortest * 100.0
            recommendations.append(
                f"DFS path is {excess:.1f}% longer than the shortest path; use DFS when any "
                "valid path is acceptable and memory is the main constraint."
            )
        if "bfs" in found:
            recommendations.append(
                "BFS guarantees the shortest path and suits multi-path mazes where path "
                "optimality matters."
            )
        if "astar" in found:
            if found["astar"]["path_length"] != shortest:
                recommendations.append("Warning: A* did not return the shortest path on this maze.")
            if "bfs" in found and found["bfs"]["explored_nodes_count"] > 0:
                ratio = found["astar"]["explored_nodes_count"] / found["bfs"]["explored_nodes_count"]
                if ratio < 0.5:
                    recommendations.append(
                        f"A* explored {(1 - ratio) * 100:.0f}% fewer nodes than BFS; A* is "
                        "recommended for large or complex mazes."
                    )
                elif ratio < 0.8:
                    recommendations.append(
                        f"A* explored {(1 - ratio) * 100:.0f}% fewer nodes than BFS while finding "
                        "an optimal path; it is a good general-purpose choice."
                    )
                else:
                    recommendations.append(
                        "A* explored nearly as many nodes as BFS on this maze; A* suits small, "
                        "simple mazes and BFS is sufficient here."
                    )

        fastest = min(found, key=lambda n: found[n]["mean_time_s"])
        recommendations.append(
            f"{fastest} had the lowest mean search time ({found[fastest]['mean_time_s']:.6f} s) "
            "on this maze."
        )
        leanest = min(found, key=lambda n: found[n]["peak_memory_bytes"])
        recommendations.append(
            f"{leanest} used the least peak memory ({found[leanest]['peak_memory_bytes']} bytes)."
        )
        return recommendations

    # ------------------------------------------------------------------
    # Complexity evaluation
    # ------------------------------------------------------------------
    def evaluate_complexity(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
    ) -> Dict[str, Any]:
        """Evaluate a maze's complexity.

        complexity_score = 100 * path_length / open_cells, where path_length
        is the number of cells on the start-to-end shortest path. Branch points
        (3+ open neighbours) and dead ends (1 open neighbour) are reported as
        statistics and are not part of the score.
        """
        try:
            matrix = prepare_matrix(maze_matrix)
            open_cells = np.argwhere(matrix == 0)
            if open_cells.size == 0:
                raise ValueError("maze has no path cells")
            if start_point is None:
                start: Coord = (int(open_cells[0][0]), int(open_cells[0][1]))
            else:
                start = parse_coordinate(start_point, "start_point")
                if not is_open(matrix, start):
                    raise ValueError(f"start_point {list(start)} is out of bounds or a wall")
            if end_point is None:
                end: Coord = farthest_point(matrix, start)
            else:
                end = parse_coordinate(end_point, "end_point")
                if not is_open(matrix, end):
                    raise ValueError(f"end_point {list(end)} is out of bounds or a wall")
        except ValueError as exc:
            return {"success": False, "error": str(exc)}

        distances = bfs_distances(matrix, start)
        reachable = end in distances
        path_length = distances[end] + 1 if reachable else 0

        branch_points = 0
        dead_ends = 0
        for r, c in open_cells:
            degree = len(passable_neighbors(matrix, (int(r), int(c))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        total_open = int(open_cells.shape[0])
        score = round(100.0 * path_length / total_open, 2) if reachable else 0.0
        medium = float(self.config.get("complexity.medium_threshold", 15.0))
        hard = float(self.config.get("complexity.hard_threshold", 30.0))
        if score >= hard:
            difficulty = "hard"
        elif score >= medium:
            difficulty = "medium"
        else:
            difficulty = "easy"

        result: Dict[str, Any] = {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "difficulty_level": difficulty,
            "open_cells": total_open,
            "maze_shape": [int(matrix.shape[0]), int(matrix.shape[1])],
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
        }
        if not reachable:
            result["error"] = "end_point is not reachable from start_point"
        return result
