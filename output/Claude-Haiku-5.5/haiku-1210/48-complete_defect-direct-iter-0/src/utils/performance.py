"""Algorithm performance comparison and maze complexity evaluation."""

import math
import statistics
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import PATH, in_bounds, to_matrix, to_point
from config import DEFAULT_ITERATIONS, DIFFICULTY_LEVELS, SOLVING_ALGORITHMS
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self) -> None:
        self._finder = PathFinder()
        self._validator = MazeValidator()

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
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with success, error, iterations, results (per algorithm:
            avg/min/max time, explored nodes, path length, found flag),
            comparison (fastest, fewest_explored, shortest_path), report (text)
            and recommendations (list[str]).
        """
        if algorithms is None:
            algorithms = list(SOLVING_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not algorithms:
            return self._failure("no algorithms specified")
        if iterations is None:
            iterations = DEFAULT_ITERATIONS
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                or iterations < 1:
            return self._failure("iterations must be a positive integer")

        report = self._validator.validate(maze_matrix, start_point, end_point)
        if not report["valid"]:
            return self._failure(report["message"])

        results: Dict[str, Dict[str, Any]] = {}
        unsupported: List[str] = []
        for raw_name in algorithms:
            name = str(raw_name).lower()
            if name not in SOLVING_ALGORITHMS:
                unsupported.append(str(raw_name))
                continue
            times: List[float] = []
            outcome: Optional[Dict[str, Any]] = None
            for _ in range(int(iterations)):
                outcome = self._finder.solve(name, maze_matrix, start_point, end_point)
                if outcome["error"]:
                    return self._failure(f"{name} failed: {outcome['error']}")
                times.append(outcome["search_time"])
            results[name] = {
                "found_solution": outcome["found_solution"],
                "avg_time": statistics.mean(times),
                "min_time": min(times),
                "max_time": max(times),
                "explored_nodes_count": outcome["explored_nodes_count"],
                "path_length": outcome["path_length"],
                "iterations": len(times),
            }

        if not results:
            return self._failure(
                f"no supported algorithms to compare; unsupported: {unsupported}"
            )

        comparison = self._comparison(results)
        recommendations = self._recommendations(results, comparison)
        text = self._format_report(results, comparison, int(iterations), unsupported)
        return {
            "success": True,
            "error": None,
            "iterations": int(iterations),
            "unsupported_algorithms": unsupported,
            "results": results,
            "comparison": comparison,
            "report": text,
            "recommendations": recommendations,
        }

    @staticmethod
    def _comparison(results: Dict[str, Dict[str, Any]]) -> Dict[str, Optional[str]]:
        found = {n: r for n, r in results.items() if r["found_solution"]}
        comparison: Dict[str, Optional[str]] = {
            "fastest": None,
            "fewest_explored": None,
            "shortest_path": None,
        }
        if not found:
            return comparison
        comparison["fastest"] = min(found, key=lambda n: found[n]["avg_time"])
        comparison["fewest_explored"] = min(
            found, key=lambda n: found[n]["explored_nodes_count"]
        )
        comparison["shortest_path"] = min(found, key=lambda n: found[n]["path_length"])
        return comparison

    @staticmethod
    def _recommendations(
        results: Dict[str, Dict[str, Any]], comparison: Dict[str, Optional[str]]
    ) -> List[str]:
        recs: List[str] = []
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            recs.append(
                "No tested algorithm found a path; verify that the maze is connected "
                "and that start and end are open cells."
            )
            return recs

        optimal = min(r["path_length"] for r in found.values())
        optimal_algos = sorted(n for n, r in found.items() if r["path_length"] == optimal)
        recs.append(
            f"Shortest path length is {optimal} cells (found by: {', '.join(optimal_algos)})."
        )

        if "dfs" in found and found["dfs"]["path_length"] > optimal:
            pct = (found["dfs"]["path_length"] - optimal) / optimal * 100
            recs.append(
                f"DFS path is {pct:.1f}% longer than the shortest path; use BFS or A* "
                "when optimality is required."
            )
        if "dfs" in found and found["dfs"]["explored_nodes_count"] > 0 \
                and "dfs" not in optimal_algos:
            recs.append("DFS suits single-path scenarios with low memory usage.")

        if "astar" in results and "bfs" in results and results["bfs"]["explored_nodes_count"] > 0:
            ratio = results["astar"]["explored_nodes_count"] / results["bfs"]["explored_nodes_count"]
            if ratio < 0.5:
                recs.append(
                    f"A* explored {ratio * 100:.0f}% of the nodes BFS explored; prefer A* "
                    "for large or complex mazes."
                )
            elif ratio < 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.0f}% of the nodes BFS explored; A* is "
                    "moderately more efficient here."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.0f}% of the nodes BFS explored; BFS is an "
                    "adequate choice for this maze."
                )

        if comparison["fastest"] is not None:
            fastest = comparison["fastest"]
            recs.append(
                f"Fastest overall: {fastest} (avg {found[fastest]['avg_time']:.6f}s)."
            )

        recommended = min(optimal_algos, key=lambda n: found[n]["avg_time"])
        recs.append(f"Recommended algorithm for optimal paths: {recommended}.")
        return recs

    @staticmethod
    def _format_report(
        results: Dict[str, Dict[str, Any]],
        comparison: Dict[str, Optional[str]],
        iterations: int,
        unsupported: List[str],
    ) -> str:
        header = (
            f"{'Algorithm':<10}{'AvgTime(s)':>14}{'MinTime(s)':>14}{'MaxTime(s)':>14}"
            f"{'Explored':>12}{'PathLen':>10}{'Found':>8}"
        )
        lines = [f"Performance comparison ({iterations} iteration(s))", header, "-" * len(header)]
        for name, r in results.items():
            lines.append(
                f"{name:<10}{r['avg_time']:>14.6f}{r['min_time']:>14.6f}{r['max_time']:>14.6f}"
                f"{r['explored_nodes_count']:>12d}{r['path_length']:>10d}"
                f"{str(r['found_solution']):>8}"
            )
        lines.append("")
        lines.append(f"Fastest: {comparison['fastest']}")
        lines.append(f"Fewest explored nodes: {comparison['fewest_explored']}")
        lines.append(f"Shortest path: {comparison['shortest_path']}")
        if unsupported:
            lines.append(f"Unsupported (skipped): {', '.join(unsupported)}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Complexity evaluation
    # ------------------------------------------------------------------
    def evaluate_complexity(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
    ) -> Dict[str, Any]:
        """Evaluate maze complexity.

        If start/end are omitted, the first and last open cells in row-major
        order are used. The path length is the BFS shortest path (0 if none).

        Complexity score (0-100), formula:
            path_ratio     = path_length / open_cells
            branch_density = branch_points / open_cells
            dead_density   = dead_ends / open_cells
            score = 100 * (0.4*min(1, 4*path_ratio)
                           + 0.3*min(1, 5*branch_density)
                           + 0.3*min(1, 5*dead_density))
        Difficulty: easy (<25), medium (<50), hard (<75), expert (>=75).
        """
        try:
            maze = to_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._failure(f"invalid maze matrix: {exc}")

        open_mask = maze == PATH
        open_count = int(np.count_nonzero(open_mask))
        if open_count == 0:
            return self._failure("maze has no open cells")

        padded = np.pad(open_mask.astype(np.int8), 1, constant_values=0)
        degree = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        ) * open_mask.astype(np.int8)
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))
        branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
        wall_count = int(maze.size - open_count)

        open_coords = np.argwhere(open_mask)
        try:
            if start_point is None:
                start = (int(open_coords[0][0]), int(open_coords[0][1]))
            else:
                start = to_point(start_point, "start_point")
                if not in_bounds(maze.shape, start) or maze[start] != PATH:
                    return self._failure(f"start_point {list(start)} is not an open cell")
            if end_point is None:
                end = (int(open_coords[-1][0]), int(open_coords[-1][1]))
            else:
                end = to_point(end_point, "end_point")
                if not in_bounds(maze.shape, end) or maze[end] != PATH:
                    return self._failure(f"end_point {list(end)} is not an open cell")
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        solved = self._finder.solve("bfs", maze, list(start), list(end))
        if solved["error"]:
            return self._failure(solved["error"])
        path_length = int(solved["path_length"])
        path_found = bool(solved["found_solution"])

        path_ratio = path_length / open_count
        branch_density = branch_points / open_count
        dead_density = dead_ends / open_count
        raw = (
            0.4 * min(1.0, 4 * path_ratio)
            + 0.3 * min(1.0, 5 * branch_density)
            + 0.3 * min(1.0, 5 * dead_density)
        )
        score = round(min(100.0, 100.0 * raw), 2)
        difficulty = "expert"
        for limit, label in DIFFICULTY_LEVELS:
            if score < limit:
                difficulty = label
                break

        statistics_info = {
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_count,
            "wall_cells": wall_count,
            "path_ratio": round(path_ratio, 4),
            "branch_density": round(branch_density, 4),
            "dead_end_density": round(dead_density, 4),
        }
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "path_found": path_found,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_count,
            "start_point": list(start),
            "end_point": list(end),
            "statistics": statistics_info,
        }

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "recommendations": [],
            "results": {},
        }
