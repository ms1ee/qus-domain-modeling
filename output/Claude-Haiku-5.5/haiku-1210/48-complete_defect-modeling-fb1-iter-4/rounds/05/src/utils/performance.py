"""Algorithm performance comparison and maze complexity evaluation."""

import statistics
import time

import numpy as np

from algorithms.common import (
    OPEN,
    bfs_distances,
    ensure_maze_array,
    in_bounds,
    neighbors,
    normalize_point,
    prepare_search_inputs,
)
from path_finder import SUPPORTED_ALGORITHMS, PathFinder, normalize_algorithm_name


class PerformanceAnalyzer:
    """Compares search algorithms and evaluates maze complexity."""

    def __init__(self, iterations=3):
        self.iterations = iterations

    def compare_algorithms(
        self, maze_matrix, start_point, end_point, algorithms=None, iterations=None
    ):
        """Benchmark search algorithms on one maze.

        Returns:
            dict with success, error, iterations, time_statistics (mean/min/max/std
            per algorithm), nodes_explored_comparison (mean per algorithm),
            path_length_comparison, solutions_found and recommendations (list[str]).
        """
        empty = {
            "success": False,
            "error": None,
            "iterations": 0,
            "time_statistics": {},
            "nodes_explored_comparison": {},
            "path_length_comparison": {},
            "solutions_found": {},
            "recommendations": [],
        }
        try:
            iters = self._resolve_iterations(iterations)
            names = self._resolve_algorithms(algorithms)
            maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            empty["error"] = str(exc)
            return empty

        finder = PathFinder()
        time_stats, nodes_cmp, length_cmp, found_cmp = {}, {}, {}, {}
        for name in names:
            runs = [finder.solve(name, maze, list(start), list(end)) for _ in range(iters)]
            if runs[0]["error"] is not None:
                empty["error"] = runs[0]["error"]
                return empty
            times = [run["search_time"] for run in runs]
            nodes = [run["explored_nodes_count"] for run in runs]
            found = all(run["found_solution"] for run in runs)
            time_stats[name] = {
                "mean": sum(times) / len(times),
                "min": min(times),
                "max": max(times),
                "std": statistics.pstdev(times) if len(times) > 1 else 0.0,
            }
            nodes_cmp[name] = sum(nodes) / len(nodes)
            length_cmp[name] = runs[0]["path_length"]
            found_cmp[name] = found

        recommendations = self._recommend(names, time_stats, nodes_cmp, length_cmp, found_cmp)
        return {
            "success": True,
            "error": None,
            "iterations": iters,
            "time_statistics": time_stats,
            "nodes_explored_comparison": nodes_cmp,
            "path_length_comparison": length_cmp,
            "solutions_found": found_cmp,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        Complexity score (0-100) = 100 * (0.5*path + 0.25*branch + 0.25*dead_end),
        where each component is its fraction of open cells scaled by 4 and capped at 1.
        Difficulty: < 30 easy, < 50 medium, < 70 hard, otherwise expert.
        If end_point is omitted, the farthest reachable cell from start is used.
        """
        empty = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "difficulty_level": "unknown",
            "start_point": None,
            "end_point": None,
        }
        try:
            maze = ensure_maze_array(maze_matrix)
            grid = maze.tolist()
            open_cells = int(np.count_nonzero(maze == OPEN))
            if open_cells == 0:
                raise ValueError("maze contains no open cells")

            if start_point is None:
                start = tuple(int(v) for v in np.argwhere(maze == OPEN)[0])
            else:
                start = normalize_point(start_point, "start point")
                self._check_open(maze, start, "start point")

            distances = bfs_distances(grid, start)
            if end_point is None:
                end = max(distances, key=distances.get)
            else:
                end = normalize_point(end_point, "end point")
                self._check_open(maze, end, "end point")

            path_length = distances[end] + 1 if end in distances else 0

            branch_points = 0
            dead_ends = 0
            for row, col in np.argwhere(maze == OPEN).tolist():
                degree = len(neighbors(grid, (row, col)))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            path_c = min(1.0, path_length / open_cells * 4)
            branch_c = min(1.0, branch_points / open_cells * 4)
            dead_c = min(1.0, dead_ends / open_cells * 4)
            score = round(100.0 * (0.5 * path_c + 0.25 * branch_c + 0.25 * dead_c), 2)
            difficulty = self._difficulty(score)
        except (TypeError, ValueError) as exc:
            empty["error"] = str(exc)
            return empty

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "open_cells": open_cells,
            "difficulty_level": difficulty,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
        }

    def _resolve_iterations(self, iterations):
        value = self.iterations if iterations is None else iterations
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if value < 1:
            raise ValueError("iterations must be at least 1")
        return int(value)

    @staticmethod
    def _resolve_algorithms(algorithms):
        if algorithms is None:
            algorithms = list(SUPPORTED_ALGORITHMS)
        elif isinstance(algorithms, str):
            algorithms = [algorithms]
        names = []
        for algorithm in algorithms:
            key = normalize_algorithm_name(algorithm)
            if key is None:
                raise ValueError(
                    f"unsupported algorithm '{algorithm}', expected one of: "
                    + ", ".join(SUPPORTED_ALGORITHMS)
                )
            if key not in names:
                names.append(key)
        if not names:
            raise ValueError("at least one algorithm must be specified")
        return names

    @staticmethod
    def _check_open(maze, point, name):
        if not in_bounds(maze.shape, point):
            raise ValueError(f"{name} {list(point)} is out of bounds for maze shape {maze.shape}")
        if maze[point] != OPEN:
            raise ValueError(f"{name} {list(point)} is a wall")

    @staticmethod
    def _difficulty(score):
        if score < 30:
            return "easy"
        if score < 50:
            return "medium"
        if score < 70:
            return "hard"
        return "expert"

    @staticmethod
    def _recommend(names, time_stats, nodes_cmp, length_cmp, found_cmp):
        recommendations = []
        valid = [name for name in names if name in time_stats]
        found = [name for name in valid if found_cmp[name]]
        if not found:
            recommendations.append(
                "No algorithm found a path between start and end; "
                "check maze connectivity and the endpoints."
            )
            return recommendations

        fastest = min(found, key=lambda n: time_stats[n]["mean"])
        recommendations.append(
            f"Fastest algorithm: {fastest} (mean {time_stats[fastest]['mean']:.6f} s)"
        )
        fewest = min(found, key=lambda n: nodes_cmp[n])
        recommendations.append(
            f"Fewest nodes explored: {fewest} (mean {nodes_cmp[fewest]:.1f} nodes)"
        )

        shortest_length = min(length_cmp[n] for n in found)
        optimal = [n for n in found if length_cmp[n] == shortest_length]
        best_optimal = min(optimal, key=lambda n: nodes_cmp[n])
        recommendations.append(
            f"Shortest path length: {shortest_length} cells, found by {', '.join(optimal)}"
        )
        for name in found:
            extra = length_cmp[name] - shortest_length
            if extra > 0:
                recommendations.append(
                    f"{name} path is {extra} cells longer than optimal; "
                    "use bfs or astar when the shortest path matters."
                )
        if "astar" in optimal and "bfs" in optimal and nodes_cmp["bfs"] > 0:
            ratio = nodes_cmp["astar"] / nodes_cmp["bfs"] * 100
            recommendations.append(
                f"astar explored {ratio:.1f}% of the nodes explored by bfs "
                "while finding an optimal path."
            )
        recommendations.append(
            f"Recommended: {best_optimal} for this maze (optimal path with the fewest explored nodes)."
        )
        recommendations.append(
            "For simple single-path mazes dfs is memory-efficient; "
            "for complex mazes prefer astar."
        )
        return recommendations
