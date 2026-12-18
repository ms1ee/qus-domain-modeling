"""Algorithm performance comparison and maze complexity evaluation."""

import math
import statistics

import numpy as np

from config import COMPLEXITY_SCALE, DEFAULT_ITERATIONS, PATH_VALUE, normalize_algorithm_name
from grid_utils import bfs_distances, neighbors
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=DEFAULT_ITERATIONS):
        """Run each algorithm several times and build a comparison report.

        Algorithm names are normalised (e.g. 'A*' -> 'astar').
        Returns dict with keys: success, error, iterations, results (per
        algorithm statistics), comparison (best algorithm per criterion) and
        recommendations (list[str]).
        """
        maze, errors = self._validator.check_format(maze_matrix)
        if errors:
            return self._error("; ".join(errors))
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._error("algorithms must be a non-empty list of algorithm names")
        names = []
        for algorithm in algorithms:
            name = normalize_algorithm_name(algorithm)
            if name is None:
                return self._error("algorithm names must be strings")
            names.append(name)
        if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
            return self._error("iterations must be a positive integer")
        start, err = self._validator.check_point(maze, start_point, "start_point")
        if err:
            return self._error(err)
        end, err = self._validator.check_point(maze, end_point, "end_point")
        if err:
            return self._error(err)

        results = {}
        for name in names:
            times = []
            explored = []
            last = None
            for _ in range(iterations):
                run = self._finder.solve(name, maze, list(start), list(end))
                if not run["success"]:
                    return self._error(run["error"])
                times.append(run["search_time"])
                explored.append(run["explored_nodes_count"])
                last = run
            results[name] = {
                "found_solution": bool(last["found_solution"]),
                "path_length": int(last["path_length"]),
                "explored_nodes_count": float(statistics.mean(explored)),
                "avg_search_time": float(statistics.mean(times)),
                "min_search_time": float(min(times)),
                "max_search_time": float(max(times)),
                "std_search_time": float(statistics.pstdev(times)),
                "iterations": iterations,
            }

        found = [n for n in results if results[n]["found_solution"]]
        comparison = {}
        recommendations = []
        if not found:
            recommendations.append(
                "No algorithm found a solution; verify that start and end are connected open cells."
            )
        else:
            comparison["fastest"] = min(found, key=lambda n: results[n]["avg_search_time"])
            comparison["fewest_explored"] = min(found, key=lambda n: results[n]["explored_nodes_count"])
            shortest_len = min(results[n]["path_length"] for n in found)
            optimal = [n for n in found if results[n]["path_length"] == shortest_len]
            comparison["shortest_path"] = min(optimal, key=lambda n: results[n]["explored_nodes_count"])
            comparison["overall"] = comparison["shortest_path"]

            recommendations.append(
                f"Fastest on average: {comparison['fastest']} "
                f"({results[comparison['fastest']]['avg_search_time']:.6f} s)"
            )
            recommendations.append(
                f"Explores fewest nodes: {comparison['fewest_explored']} "
                f"({results[comparison['fewest_explored']]['explored_nodes_count']:.1f} nodes)"
            )
            recommendations.append(
                f"Shortest path length: {shortest_len} cells "
                f"(found by {', '.join(optimal)})"
            )
            if "astar" in found and "bfs" in found:
                bfs_nodes = results["bfs"]["explored_nodes_count"]
                if bfs_nodes > 0:
                    ratio = results["astar"]["explored_nodes_count"] / bfs_nodes * 100.0
                    recommendations.append(
                        f"A* explores {ratio:.1f}% of the nodes visited by BFS; "
                        "recommended for large or complex mazes."
                    )
            if "bfs" in found:
                recommendations.append(
                    "BFS guarantees the shortest path; recommended for multi-path mazes."
                )
            if "dfs" in found and results["dfs"]["path_length"] > shortest_len:
                recommendations.append(
                    "DFS finds a valid but not necessarily shortest path; suitable for "
                    "single-path mazes where low memory use matters."
                )
            recommendations.append(f"Overall recommendation: {comparison['overall']}")

        return {
            "success": True,
            "error": None,
            "iterations": iterations,
            "results": results,
            "comparison": comparison,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix):
        """Evaluate structural complexity of a maze.

        Returns dict with keys: success, error, complexity_score (0-100),
        difficulty (Easy/Medium/Hard/Expert) and statistics (path_length,
        branch_points, dead_ends, open_cells, wall_cells, shape).
        Path length is the approximate longest shortest path (double BFS sweep),
        counted in cells.
        """
        maze, errors = self._validator.check_format(maze_matrix)
        if errors:
            return self._complexity_error("; ".join(errors))
        open_positions = [
            (int(r), int(c)) for r, c in zip(*np.nonzero(maze == PATH_VALUE))
        ]
        if not open_positions:
            return self._complexity_error("maze contains no open path cells")

        dead_ends = 0
        branch_points = 0
        for node in open_positions:
            degree = sum(1 for _ in neighbors(maze, node))
            if degree == 1:
                dead_ends += 1
            elif degree >= 3:
                branch_points += 1

        first = open_positions[0]
        _, far_a = bfs_distances(maze, first)
        distances, far_b = bfs_distances(maze, far_a)
        path_length = distances[far_b] + 1

        raw = path_length + 0.5 * branch_points + 0.5 * dead_ends
        score = round(100.0 * (1.0 - math.exp(-raw / COMPLEXITY_SCALE)), 2)
        if score < 25.0:
            difficulty = "Easy"
        elif score < 50.0:
            difficulty = "Medium"
        elif score < 75.0:
            difficulty = "Hard"
        else:
            difficulty = "Expert"

        total = int(maze.size)
        open_count = len(open_positions)
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "statistics": {
                "path_length": int(path_length),
                "branch_points": int(branch_points),
                "dead_ends": int(dead_ends),
                "open_cells": open_count,
                "wall_cells": total - open_count,
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "open_ratio": round(open_count / total, 4),
            },
        }

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "iterations": 0,
            "results": {},
            "comparison": {},
            "recommendations": [],
        }

    @staticmethod
    def _complexity_error(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "difficulty": None,
            "statistics": {},
        }
