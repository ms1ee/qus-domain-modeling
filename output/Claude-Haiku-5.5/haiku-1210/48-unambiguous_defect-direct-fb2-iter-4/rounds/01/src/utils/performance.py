"""Algorithm performance comparison and maze complexity evaluation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.grid_utils import PATH, bfs_distances
from config import DEFAULT_ITERATIONS
from maze_validator import MazeValidator
from path_finder import PathFinder, normalize_solver_name


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self) -> None:
        self.validator = MazeValidator()
        self.path_finder = PathFinder()

    # ------------------------------------------------------------------
    # Algorithm comparison
    # ------------------------------------------------------------------
    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Any, iterations: Any = DEFAULT_ITERATIONS) -> Dict[str, Any]:
        """Run each algorithm `iterations` times and build a comparison report.

        Returns a dict with success, error, results (per algorithm statistics),
        comparison, recommendations (list[str]) and report (text).
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "results": {},
            "comparison": {},
            "recommendations": [],
            "report": "",
        }
        try:
            names = self._normalize_algorithms(algorithms)
            iters = self._check_iterations(iterations)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        validation = self.validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            result["error"] = f"invalid maze input: {validation['message']}"
            return result

        maze = np.asarray(maze_matrix, dtype=np.uint8)
        per_algorithm: Dict[str, Dict[str, Any]] = {}
        for name in names:
            times: List[float] = []
            explored: List[int] = []
            found_all = True
            path_length = 0
            for _ in range(iters):
                outcome = self.path_finder.solve(name, maze, start_point, end_point)
                if outcome.get("error"):
                    result["error"] = outcome["error"]
                    return result
                times.append(outcome["search_time"])
                explored.append(outcome["explored_nodes_count"])
                found_all = found_all and outcome["found_solution"]
                path_length = outcome["path_length"]
            per_algorithm[name] = {
                "found_solution": found_all,
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "avg_explored_nodes": float(np.mean(explored)),
                "path_length": int(path_length),
                "iterations": iters,
            }

        result["results"] = per_algorithm
        result["comparison"] = self._compare(per_algorithm)
        result["recommendations"] = self._recommend(per_algorithm, result["comparison"])
        result["report"] = self._format_report(per_algorithm, result["comparison"],
                                               result["recommendations"])
        result["success"] = True
        return result

    @staticmethod
    def _normalize_algorithms(algorithms: Any) -> List[str]:
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names: List[str] = []
        for item in algorithms:
            name = normalize_solver_name(item)
            if name not in names:
                names.append(name)
        return names

    @staticmethod
    def _check_iterations(iterations: Any) -> int:
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be a positive integer")
        if iterations < 1:
            raise ValueError("iterations must be a positive integer")
        return int(iterations)

    @staticmethod
    def _compare(results: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        found = [n for n, s in results.items() if s["found_solution"]]
        comparison: Dict[str, Any] = {
            "time_by_algorithm": {n: s["avg_search_time"] for n, s in results.items()},
            "explored_by_algorithm": {n: s["avg_explored_nodes"] for n, s in results.items()},
            "path_length_by_algorithm": {n: s["path_length"] for n, s in results.items()},
            "found_by_algorithm": {n: s["found_solution"] for n, s in results.items()},
            "fastest_algorithm": None,
            "least_explored_algorithm": None,
            "shortest_path_length": None,
            "optimal_algorithms": [],
        }
        if found:
            comparison["fastest_algorithm"] = min(
                found, key=lambda n: results[n]["avg_search_time"])
            comparison["least_explored_algorithm"] = min(
                found, key=lambda n: results[n]["avg_explored_nodes"])
            shortest = min(results[n]["path_length"] for n in found)
            comparison["shortest_path_length"] = shortest
            comparison["optimal_algorithms"] = [
                n for n in found if results[n]["path_length"] == shortest]
        return comparison

    @staticmethod
    def _recommend(results: Dict[str, Dict[str, Any]], comparison: Dict[str, Any]) -> List[str]:
        recs: List[str] = []
        found = [n for n, s in results.items() if s["found_solution"]]
        if not found:
            recs.append("No algorithm found a path; verify start/end points and maze connectivity.")
            return recs

        fastest = comparison["fastest_algorithm"]
        recs.append(
            f"For the fastest search on this maze, use {fastest} "
            f"(avg {results[fastest]['avg_search_time']:.6f} s)."
        )
        optimal = comparison["optimal_algorithms"]
        shortest = comparison["shortest_path_length"]
        if optimal:
            best = min(optimal, key=lambda n: results[n]["avg_search_time"])
            recs.append(
                f"For the shortest path (length {shortest}), use {', '.join(optimal)}; "
                f"{best} is the fastest of these."
            )
        if "astar" in found and "bfs" in found and results["bfs"]["avg_explored_nodes"] > 0:
            ratio = results["astar"]["avg_explored_nodes"] / results["bfs"]["avg_explored_nodes"]
            reduction = (1.0 - ratio) * 100.0
            if reduction >= 0:
                recs.append(
                    f"A* explored {reduction:.1f}% fewer nodes than BFS; "
                    f"prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {-reduction:.1f}% more nodes than BFS on this maze; "
                    f"BFS is a reasonable choice here."
                )
        if "dfs" in found and shortest is not None and results["dfs"]["path_length"] > shortest:
            recs.append(
                "DFS returned a longer path than the optimal one; use it only when any "
                "path is acceptable and memory is limited."
            )
        return recs

    @staticmethod
    def _format_report(results: Dict[str, Dict[str, Any]], comparison: Dict[str, Any],
                       recommendations: List[str]) -> str:
        lines = ["Algorithm performance comparison", "=" * 34]
        lines.append(f"{'algorithm':<10}{'found':<8}{'avg time (s)':<16}"
                     f"{'avg explored':<16}{'path length':<12}")
        for name, s in results.items():
            lines.append(
                f"{name:<10}{str(s['found_solution']):<8}{s['avg_search_time']:<16.6f}"
                f"{s['avg_explored_nodes']:<16.1f}{s['path_length']:<12}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recommendations)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Complexity evaluation
    # ------------------------------------------------------------------
    def evaluate_complexity(self, maze_matrix: Any) -> Dict[str, Any]:
        """Compute structural statistics and a complexity score for a maze.

        Score (0-100) combines maze size, solution path length, branch point
        density and dead end density.
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty_level": None,
            "statistics": {},
        }
        validation = self.validator.validate(maze_matrix, check_connectivity=False)
        if not validation["valid"]:
            result["error"] = f"invalid maze input: {validation['message']}"
            return result

        maze = np.asarray(maze_matrix, dtype=np.uint8)
        open_mask = maze == PATH
        open_cells = int(np.count_nonzero(open_mask))
        if open_cells == 0:
            result["error"] = "maze has no open path cells"
            return result

        padded = np.pad(open_mask.astype(np.int32), 1)
        neighbor_count = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                          + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_points = int(np.count_nonzero(open_mask & (neighbor_count >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (neighbor_count == 1)))

        first = np.argwhere(open_mask)[0]
        start = (int(first[0]), int(first[1]))
        distances = bfs_distances(maze, start)
        end, path_length = max(distances.items(), key=lambda item: item[1])

        branch_density = branch_points / open_cells
        dead_density = dead_ends / open_cells
        size_term = min(1.0, open_cells / 800.0) * 40.0
        path_term = min(1.0, path_length / 150.0) * 30.0
        branch_term = min(1.0, branch_density / 0.25) * 15.0
        dead_term = min(1.0, dead_density / 0.15) * 15.0
        score = round(min(100.0, size_term + path_term + branch_term + dead_term), 2)

        if score < 25:
            difficulty = "Easy"
        elif score < 50:
            difficulty = "Medium"
        elif score < 75:
            difficulty = "Hard"
        else:
            difficulty = "Very Hard"

        result.update(
            success=True,
            complexity_score=float(score),
            difficulty_level=difficulty,
            statistics={
                "maze_shape": list(maze.shape),
                "total_cells": int(maze.size),
                "open_cells": open_cells,
                "wall_cells": int(maze.size - open_cells),
                "path_length": int(path_length),
                "start_point": [start[0], start[1]],
                "end_point": [int(end[0]), int(end[1])],
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "branch_density": round(branch_density, 4),
                "dead_end_density": round(dead_density, 4),
            },
        )
        return result
