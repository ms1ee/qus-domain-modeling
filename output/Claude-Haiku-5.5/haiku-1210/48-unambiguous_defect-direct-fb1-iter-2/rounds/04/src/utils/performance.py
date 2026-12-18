"""Algorithm benchmarking and maze complexity evaluation."""

import config
from algorithms.bfs_solver import solve_bfs
from algorithms.common import (
    PATH,
    as_maze,
    neighbors4,
    normalize_algorithm,
    prepare_inputs,
    to_point,
)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self.finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=None):
        """Benchmark algorithms on one maze.

        Args:
            algorithms: list of names ("dfs", "bfs", "astar"); defaults to all.
            iterations: number of timed runs per algorithm; defaults to config.

        Returns dict with success, error, maze_size, iterations, results (per
        algorithm: found_solution, path_length, avg/min/max search_time,
        avg_explored_nodes), comparison (fastest, fewest_explored_nodes,
        shortest_path_length, optimal_algorithms), recommendations (list[str])
        and recommended_algorithm.
        """
        try:
            maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)
            names = self._normalize_algorithms(algorithms)
            runs = self._normalize_iterations(iterations)
        except ValueError as exc:
            return self._error(str(exc))

        results = {}
        for name in names:
            times, explored = [], []
            found_all = True
            path_length = 0
            for _ in range(runs):
                res = self.finder.solve(name, maze, start, end)
                if res["error"] is not None:
                    return self._error(res["error"])
                times.append(res["search_time"])
                explored.append(res["explored_nodes_count"])
                found_all = found_all and res["found_solution"]
                path_length = res["path_length"]
            results[name] = {
                "found_solution": bool(found_all),
                "path_length": int(path_length),
                "avg_search_time": sum(times) / len(times),
                "min_search_time": min(times),
                "max_search_time": max(times),
                "avg_explored_nodes": sum(explored) / len(explored),
                "iterations": runs,
            }

        comparison = self._compare(results, names)
        recommendations, recommended = self._recommendations(results, names, comparison)
        return {
            "success": True,
            "error": None,
            "maze_size": [int(maze.shape[0]), int(maze.shape[1])],
            "iterations": runs,
            "results": results,
            "comparison": comparison,
            "recommendations": recommendations,
            "recommended_algorithm": recommended,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate structural complexity of a maze.

        If start/end are omitted, the first and last open cells (row-major) are used.
        Returns dict with success, error, complexity_score, difficulty and statistics
        (rows, cols, open_cells, wall_cells, path_length, branch_points, dead_ends,
        path_found).
        """
        try:
            maze = as_maze(maze_matrix)
            open_cells = [tuple(int(v) for v in rc) for rc in zip(*__import__("numpy").nonzero(maze == PATH))]
            if not open_cells:
                raise ValueError("maze has no open cells")
            start = open_cells[0] if start_point is None else to_point(start_point, maze.shape, "start_point")
            end = open_cells[-1] if end_point is None else to_point(end_point, maze.shape, "end_point")
            if maze[start] != PATH or maze[end] != PATH:
                raise ValueError("start_point and end_point must be open cells")
        except ValueError as exc:
            return {"success": False, "error": str(exc), "complexity_score": None, "difficulty": None, "statistics": None}

        branch_points = 0
        dead_ends = 0
        for r, c in open_cells:
            degree = sum(1 for _ in neighbors4(maze, r, c))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        solution = solve_bfs(maze, start, end)
        path_found = solution["found_solution"]
        path_length = solution["path_length"] if path_found else 0

        weights = config.COMPLEXITY_WEIGHTS
        score = round(
            weights["path_length"] * path_length
            + weights["branch_points"] * branch_points
            + weights["dead_ends"] * dead_ends,
            2,
        )
        difficulty = self._difficulty(score)
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "statistics": {
                "rows": int(maze.shape[0]),
                "cols": int(maze.shape[1]),
                "open_cells": len(open_cells),
                "wall_cells": int(maze.size - len(open_cells)),
                "path_length": int(path_length),
                "path_found": bool(path_found),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
            },
        }

    # ----- helpers -----

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "maze_size": None,
            "iterations": 0,
            "results": {},
            "comparison": {},
            "recommendations": [],
            "recommended_algorithm": None,
        }

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            algorithms = config.DEFAULT_ALGORITHMS
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            raise ValueError("algorithms must be a list of algorithm names")
        if len(algorithms) == 0:
            raise ValueError("algorithms list must not be empty")
        names = []
        for algo in algorithms:
            name = normalize_algorithm(algo, PathFinder.SOLVERS)
            if name not in names:
                names.append(name)
        return names

    @staticmethod
    def _normalize_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, int):
            raise ValueError("iterations must be a positive integer")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return iterations

    @staticmethod
    def _compare(results, names):
        found = [n for n in names if results[n]["found_solution"]]
        if not found:
            return {
                "fastest": None,
                "fewest_explored_nodes": None,
                "shortest_path_length": None,
                "optimal_algorithms": [],
            }
        shortest = min(results[n]["path_length"] for n in found)
        return {
            "fastest": min(found, key=lambda n: results[n]["avg_search_time"]),
            "fewest_explored_nodes": min(found, key=lambda n: results[n]["avg_explored_nodes"]),
            "shortest_path_length": shortest,
            "optimal_algorithms": [n for n in found if results[n]["path_length"] == shortest],
        }

    @staticmethod
    def _recommendations(results, names, comparison):
        messages = []
        found = [n for n in names if results[n]["found_solution"]]
        if not found:
            messages.append("No algorithm found a path; verify that start and end are connected.")
            return messages, None

        shortest = comparison["shortest_path_length"]
        for n in found:
            if results[n]["path_length"] > shortest:
                messages.append(
                    f"{n.upper()} returned a path of length {results[n]['path_length']}, longer than "
                    f"the optimal length {shortest}; avoid it when the shortest path matters."
                )

        recommended = min(comparison["optimal_algorithms"], key=lambda n: results[n]["avg_search_time"])
        messages.append(
            f"Recommended algorithm: {recommended.upper()} (optimal path length with the lowest "
            "average search time among optimal algorithms)."
        )

        if "astar" in found and "bfs" in found:
            a_exp = results["astar"]["avg_explored_nodes"]
            b_exp = results["bfs"]["avg_explored_nodes"]
            if b_exp > 0 and a_exp < b_exp:
                saving = 100.0 * (1.0 - a_exp / b_exp)
                messages.append(
                    f"A* explored {saving:.1f}% fewer nodes than BFS on this maze; prefer A* for complex mazes."
                )
        if "dfs" in names and "dfs" in found and results["dfs"]["path_length"] > shortest:
            messages.append(
                "DFS needs little memory for a single path but does not guarantee the shortest path."
            )
        return messages, recommended

    @staticmethod
    def _difficulty(score):
        for upper, label in config.DIFFICULTY_THRESHOLDS:
            if score < upper:
                return label
        return config.EXPERT_LABEL
