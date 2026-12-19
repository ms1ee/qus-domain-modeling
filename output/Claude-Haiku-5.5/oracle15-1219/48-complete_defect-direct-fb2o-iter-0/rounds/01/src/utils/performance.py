"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import check_binary_grid, in_bounds, to_coordinate
from config import (
    DEFAULT_COMPARISON_ALGORITHMS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    EXPERT_LABEL,
    MAX_ITERATIONS,
    PASSABLE,
    SOLVING_ALGORITHMS,
)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self._finder = path_finder or PathFinder()

    # ------------------------------------------------------------------
    # Algorithm comparison
    # ------------------------------------------------------------------
    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Run several solvers repeatedly and compare their performance.

        Args:
            maze_matrix: 2D maze matrix (0/1).
            start_point: ``[row, column]`` start coordinate.
            end_point: ``[row, column]`` end coordinate.
            algorithms: Iterable of ``"dfs"``, ``"bfs"``, ``"astar"``. Defaults to all three.
            iterations: Positive integer number of repetitions per algorithm.

        Returns:
            dict: success, error, results (per-algorithm statistics),
            comparison (fastest, fewest explored, shortest path, ratios),
            report (text table), recommendations (list of str).
        """
        try:
            grid = check_binary_grid(maze_matrix)
            names = self._normalise_algorithms(algorithms)
            iterations = self._check_iterations(iterations)
            start = to_coordinate(start_point)
            end = to_coordinate(end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(f"invalid input: {exc}")

        for label, point in (("start", start), ("end", end)):
            if not in_bounds(grid.shape, point):
                return self._failure(
                    f"{label} point {list(point)} is out of bounds for shape {grid.shape}"
                )

        results = {}
        for name in names:
            times = []
            explored = []
            last = None
            for _ in range(iterations):
                last = self._finder.solve(name, grid, start, end)
                if last["error"]:
                    return self._failure(last["error"])
                times.append(last["search_time"])
                explored.append(last["explored_nodes_count"])
            results[name] = {
                "found_solution": last["found_solution"],
                "path_length": last["path_length"],
                "explored_nodes_count": last["explored_nodes_count"],
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "avg_explored_nodes": float(np.mean(explored)),
                "iterations": iterations,
            }

        comparison = self._compare(results, names)
        recommendations = self._recommend(results, comparison)
        report = self._format_report(results, names)
        return {
            "success": True,
            "error": None,
            "results": results,
            "comparison": comparison,
            "report": report,
            "recommendations": recommendations,
        }

    @staticmethod
    def _normalise_algorithms(algorithms):
        if algorithms is None:
            algorithms = list(DEFAULT_COMPARISON_ALGORITHMS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            raise TypeError("algorithms must be a list of algorithm names")
        names = []
        for item in algorithms:
            name = item.strip().lower() if isinstance(item, str) else str(item)
            if name not in SOLVING_ALGORITHMS:
                raise ValueError(
                    f"unsupported algorithm {item!r}; choose from {', '.join(SOLVING_ALGORITHMS)}"
                )
            if name not in names:
                names.append(name)
        if not names:
            raise ValueError("at least one algorithm must be specified")
        return names

    @staticmethod
    def _check_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        iterations = int(iterations)
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        if iterations > MAX_ITERATIONS:
            raise ValueError(f"iterations must be at most {MAX_ITERATIONS}, got {iterations}")
        return iterations

    @staticmethod
    def _compare(results, names):
        found = [n for n in names if results[n]["found_solution"]]
        comparison = {
            "found_by": found,
            "fastest": None,
            "fewest_explored": None,
            "shortest_path": None,
            "optimal_path_length": None,
            "explored_ratio_vs_bfs_pct": {},
            "path_overhead_vs_optimal_pct": {},
        }
        if not found:
            return comparison
        comparison["fastest"] = min(found, key=lambda n: results[n]["avg_search_time"])
        comparison["fewest_explored"] = min(
            found, key=lambda n: results[n]["explored_nodes_count"]
        )
        optimal = min(results[n]["path_length"] for n in found)
        comparison["optimal_path_length"] = optimal
        comparison["shortest_path"] = [n for n in found if results[n]["path_length"] == optimal]
        bfs_explored = results["bfs"]["explored_nodes_count"] if "bfs" in found else 0
        for name in found:
            if bfs_explored > 0:
                comparison["explored_ratio_vs_bfs_pct"][name] = round(
                    results[name]["explored_nodes_count"] / bfs_explored * 100.0, 2
                )
            if optimal > 0:
                overhead = (results[name]["path_length"] - optimal) / optimal * 100.0
                comparison["path_overhead_vs_optimal_pct"][name] = round(overhead, 2)
        return comparison

    @staticmethod
    def _recommend(results, comparison):
        recommendations = []
        found = comparison["found_by"]
        if not found:
            recommendations.append(
                "No compared algorithm found a path between the start and end points; "
                "verify that the maze is connected."
            )
            return recommendations

        fastest = comparison["fastest"]
        recommendations.append(
            f"Fastest average runtime: {fastest} "
            f"({results[fastest]['avg_search_time']:.6f} s); prefer it when speed matters most."
        )
        optimal = comparison["optimal_path_length"]
        if len(comparison["shortest_path"]) == len(found):
            recommendations.append(
                f"All algorithms found paths of equal length {optimal}."
            )
        else:
            recommendations.append(
                f"Shortest path length {optimal} achieved by "
                f"{', '.join(comparison['shortest_path'])}; use BFS or A* when optimality is required."
            )
        if "astar" in found and "bfs" in found:
            ratio = comparison["explored_ratio_vs_bfs_pct"]["astar"]
            recommendations.append(
                f"A* explored {ratio:.1f}% of the nodes explored by BFS; "
                "A* is preferred for large or complex mazes."
            )
        if "dfs" in found and comparison["path_overhead_vs_optimal_pct"].get("dfs", 0) > 0:
            overhead = comparison["path_overhead_vs_optimal_pct"]["dfs"]
            recommendations.append(
                f"DFS paths are {overhead:.1f}% longer than optimal; use DFS only when memory "
                "is constrained and any valid path is acceptable."
            )
        if "dfs" in found and results["dfs"]["explored_nodes_count"] <= results["dfs"]["path_length"]:
            recommendations.append(
                "DFS needs little memory on single-path mazes, making it a good choice for "
                "simple, tree-like layouts."
            )
        return recommendations

    @staticmethod
    def _format_report(results, names):
        header = (
            f"{'Algorithm':<10}{'Found':<7}{'Avg time (s)':<16}{'Min (s)':<14}"
            f"{'Max (s)':<14}{'Avg explored':<14}{'Path length':<12}"
        )
        lines = ["Algorithm performance comparison", header, "-" * len(header)]
        for name in names:
            r = results[name]
            lines.append(
                f"{name:<10}{str(r['found_solution']):<7}{r['avg_search_time']:<16.6f}"
                f"{r['min_search_time']:<14.6f}{r['max_search_time']:<14.6f}"
                f"{r['avg_explored_nodes']:<14.1f}{r['path_length']:<12}"
            )
        return "\n".join(lines)

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "results": {},
            "comparison": {},
            "report": "",
            "recommendations": [],
        }

    # ------------------------------------------------------------------
    # Complexity evaluation
    # ------------------------------------------------------------------
    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate how complex a maze is.

        Branch points are open cells with 3 or 4 open neighbours; dead ends have
        exactly one. The score combines normalised path length, branch density
        and dead-end density into a value from 0 to 100.

        Args:
            maze_matrix: 2D maze matrix (0/1).
            start_point: Optional ``[row, column]``; defaults to the first open cell.
            end_point: Optional ``[row, column]``; defaults to the last open cell.

        Returns:
            dict: success, error, complexity_score (float), difficulty (str),
            path_length, path_found, branch_points, dead_ends, open_cells,
            total_cells, start_point, end_point, statistics (dict).
        """
        try:
            grid = check_binary_grid(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._complexity_failure(f"invalid maze matrix: {exc}")

        passable = grid == PASSABLE
        open_coords = np.argwhere(passable)
        if open_coords.shape[0] == 0:
            return self._complexity_failure("maze has no passable cells")

        try:
            if start_point is None:
                start = (int(open_coords[0][0]), int(open_coords[0][1]))
            else:
                start = to_coordinate(start_point)
            if end_point is None:
                end = (int(open_coords[-1][0]), int(open_coords[-1][1]))
            else:
                end = to_coordinate(end_point)
        except (TypeError, ValueError) as exc:
            return self._complexity_failure(f"invalid point: {exc}")

        for label, point in (("start", start), ("end", end)):
            if not in_bounds(grid.shape, point):
                return self._complexity_failure(
                    f"{label} point {list(point)} is out of bounds for shape {grid.shape}"
                )
            if not passable[point]:
                return self._complexity_failure(f"{label} point {list(point)} is a wall")

        rows, cols = grid.shape
        padded = np.pad(passable.astype(np.int32), 1)
        degree = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        degree = degree * passable
        open_cells = int(open_coords.shape[0])
        branch_points = int(np.count_nonzero(degree >= 3))
        dead_ends = int(np.count_nonzero(degree == 1))

        search = self._finder.solve("bfs", grid, start, end)
        path_found = bool(search["found_solution"])
        path_length = int(search["path_length"]) if path_found else 0

        length_factor = min(1.0, path_length / max(1, rows + cols))
        branch_factor = min(1.0, branch_points / open_cells * 4.0)
        dead_factor = min(1.0, dead_ends / open_cells * 4.0)
        score = round(100.0 * (0.4 * length_factor + 0.3 * branch_factor + 0.3 * dead_factor), 2)
        difficulty = self._difficulty(score)

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "path_length": path_length,
            "path_found": path_found,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_cells,
            "total_cells": int(grid.size),
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "branch_density": round(branch_points / open_cells, 4),
                "dead_end_density": round(dead_ends / open_cells, 4),
            },
        }

    @staticmethod
    def _difficulty(score):
        for limit, label in DIFFICULTY_THRESHOLDS:
            if score < limit:
                return label
        return EXPERT_LABEL

    @staticmethod
    def _complexity_failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": None,
            "difficulty": None,
            "path_length": 0,
            "path_found": False,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "total_cells": 0,
            "start_point": None,
            "end_point": None,
            "statistics": {},
        }
