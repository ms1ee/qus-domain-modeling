"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import math

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    count_components,
    distance_map,
    find_farthest,
    check_maze_array,
    prepare_solver_inputs,
)
from config import (
    COMPLEXITY_WEIGHTS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    DIFFICULTY_TOP_LABEL,
    SUPPORTED_SOLVERS,
)
from path_finder import PathFinder


def _failure(message):
    """Standard failure payload for analysis functions."""
    return {"success": False, "error": message, "results": {}, "comparison": {},
            "recommendations": []}


def _is_positive_int(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, bool) and value >= 1


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self.path_finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Run each algorithm several times and build a comparison report.

        Returns a dict with: success, error, start_point, end_point, iterations,
        results (per-algorithm statistics), comparison (time, explored nodes and
        path length comparison) and recommendations (list of str).
        """
        if algorithms is None:
            algorithms = list(SUPPORTED_SOLVERS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        try:
            maze, start, end = prepare_solver_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return _failure(str(exc))
        if not _is_positive_int(iterations):
            return _failure("iterations must be a positive integer")

        names = []
        for alg in algorithms:
            if not isinstance(alg, str):
                return _failure(f"algorithm names must be strings, got {alg!r}")
            name = alg.strip().lower()
            if name not in SUPPORTED_SOLVERS:
                return _failure(f"unsupported algorithm '{alg}'; choose from {', '.join(SUPPORTED_SOLVERS)}")
            if name not in names:
                names.append(name)
        if not names:
            return _failure("no algorithms specified for comparison")

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                res = self.path_finder.solve(name, maze, start, end)
                if not res["success"]:
                    return _failure(res["error"])
                times.append(res["search_time"])
                last = res
            results[name] = {
                "found_solution": last["found_solution"],
                "average_search_time": float(np.mean(times)),
                "min_search_time": float(min(times)),
                "max_search_time": float(max(times)),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "iterations": int(iterations),
            }

        return {
            "success": True,
            "error": None,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "iterations": int(iterations),
            "results": results,
            "comparison": self._build_comparison(results),
            "recommendations": self._build_recommendations(results),
        }

    @staticmethod
    def _build_comparison(results):
        """Summaries of time, explored nodes and path length across algorithms."""
        comparison = {
            "time_by_algorithm": {k: v["average_search_time"] for k, v in results.items()},
            "explored_by_algorithm": {k: v["explored_nodes_count"] for k, v in results.items()},
            "path_length_by_algorithm": {k: v["path_length"] for k, v in results.items()},
            "fastest": None,
            "fewest_explored": None,
            "shortest_path_length": None,
            "optimal_algorithms": [],
        }
        found = {k: v for k, v in results.items() if v["found_solution"]}
        if found:
            comparison["fastest"] = min(found, key=lambda k: found[k]["average_search_time"])
            comparison["fewest_explored"] = min(found, key=lambda k: found[k]["explored_nodes_count"])
            shortest = min(v["path_length"] for v in found.values())
            comparison["shortest_path_length"] = shortest
            comparison["optimal_algorithms"] = sorted(
                k for k, v in found.items() if v["path_length"] == shortest
            )
        return comparison

    @staticmethod
    def _build_recommendations(results):
        """Produce human-readable algorithm recommendations."""
        recs = []
        for name in sorted(results):
            if not results[name]["found_solution"]:
                recs.append(f"{name} did not find a path; verify that start and end are connected.")
        found = {k: v for k, v in results.items() if v["found_solution"]}
        if not found:
            recs.append("No algorithm found a path; the maze may be disconnected between "
                        "start and end. Validate the maze before solving.")
            return recs

        shortest = min(v["path_length"] for v in found.values())
        optimal = sorted(k for k, v in found.items() if v["path_length"] == shortest)
        recs.append(f"Optimal path length is {shortest} steps; use {' or '.join(optimal)} "
                    f"when the shortest path is required.")
        for name in sorted(found):
            if name not in optimal:
                extra = found[name]["path_length"] - shortest
                recs.append(f"{name} returns a path {extra} steps longer than optimal; "
                            f"avoid it when path quality matters.")
        fastest = min(found, key=lambda k: found[k]["average_search_time"])
        recs.append(f"Fastest average search time: {fastest} "
                    f"({found[fastest]['average_search_time']:.6f} s).")
        fewest = min(found, key=lambda k: found[k]["explored_nodes_count"])
        recs.append(f"Fewest nodes explored: {fewest} "
                    f"({found[fewest]['explored_nodes_count']} nodes).")
        if "astar" in found and "bfs" in found and found["bfs"]["explored_nodes_count"] > 0:
            ratio = found["astar"]["explored_nodes_count"] / found["bfs"]["explored_nodes_count"]
            recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS; "
                        f"prefer A* for large or complex mazes.")
        if "dfs" in found and "dfs" not in optimal:
            recs.append("DFS uses little memory and suits single-path searches where "
                        "optimality is not required.")
        final = min(optimal, key=lambda k: found[k]["explored_nodes_count"])
        recs.append(f"Recommended algorithm: {final}.")
        return recs

    def evaluate_complexity(self, maze_matrix):
        """Compute structural statistics and a complexity score for a maze.

        The score grows with the number of open cells (maze size), branch
        points, dead ends and the length of the longest shortest-path from the
        first open cell. Returns a dict with: success, error, complexity_score,
        difficulty, path_length, branch_points, dead_ends and statistics.
        """
        try:
            maze = check_maze_array(maze_matrix)
        except ValueError as exc:
            return {"success": False, "error": str(exc), "complexity_score": None,
                    "difficulty": None, "statistics": {}}

        open_mask = maze == PATH_VALUE
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            return {"success": False, "error": "maze has no open cells", "complexity_score": None,
                    "difficulty": None, "statistics": {}}

        padded = np.pad(open_mask.astype(np.int64), 1, mode="constant")
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

        first = np.argwhere(open_mask)[0]
        start = (int(first[0]), int(first[1]))
        end = find_farthest(maze, start)
        path_length = int(distance_map(maze, start)[end[0], end[1]])
        components = count_components(maze)

        w = COMPLEXITY_WEIGHTS
        score = (w["size"] * math.log2(open_cells + 1)
                 + w["branch"] * branch_points
                 + w["dead_end"] * dead_ends
                 + w["path"] * path_length)
        score = round(float(score), 2)
        difficulty = DIFFICULTY_TOP_LABEL
        for limit, label in DIFFICULTY_THRESHOLDS:
            if score < limit:
                difficulty = label
                break

        rows, cols = maze.shape
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": {
                "rows": rows,
                "cols": cols,
                "total_cells": int(maze.size),
                "open_cells": open_cells,
                "wall_cells": int(maze.size) - open_cells,
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "components": components,
            },
        }

    # Aliases for the complexity evaluation.
    def analyze_complexity(self, maze_matrix):
        """Alias of evaluate_complexity."""
        return self.evaluate_complexity(maze_matrix)

    def calculate_complexity(self, maze_matrix):
        """Alias of evaluate_complexity."""
        return self.evaluate_complexity(maze_matrix)

    def evaluate_maze_complexity(self, maze_matrix):
        """Alias of evaluate_complexity."""
        return self.evaluate_complexity(maze_matrix)
