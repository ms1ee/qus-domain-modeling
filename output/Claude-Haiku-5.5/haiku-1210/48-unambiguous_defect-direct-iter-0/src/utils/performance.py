"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import math
import numbers

import numpy as np

from algorithms.common import bfs_distances, check_maze_matrix
from config import DEFAULT_ITERATIONS, PATH, SUPPORTED_SOLVERS
from path_finder import PathFinder


def _error(message):
    return {"success": False, "error": message}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=DEFAULT_ITERATIONS,
    ):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: numpy.ndarray or nested list.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.
            algorithms: List of "dfs", "bfs", "astar". Defaults to all.
            iterations: Number of repetitions per algorithm (>= 1).

        Returns:
            dict with keys success, results, comparison, recommendations (list[str]), error.
        """
        try:
            maze = check_maze_matrix(maze_matrix)
        except ValueError as exc:
            return _error(str(exc))

        if algorithms is None:
            algorithms = list(SUPPORTED_SOLVERS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            return _error("algorithms must be a non-empty list of algorithm names")
        names = []
        for algo in algorithms:
            if not isinstance(algo, str) or algo.strip().lower() not in SUPPORTED_SOLVERS:
                return _error(f"Unsupported algorithm {algo!r}; choose from {list(SUPPORTED_SOLVERS)}")
            names.append(algo.strip().lower())

        if isinstance(iterations, bool) or not isinstance(iterations, numbers.Integral) or iterations < 1:
            return _error("iterations must be a positive integer")

        finder = PathFinder()
        results = {}
        for name in names:
            times, explored, lengths, found_flags = [], [], [], []
            for _ in range(int(iterations)):
                outcome = finder.solve(name, maze, start_point, end_point)
                if not outcome["success"]:
                    return _error(outcome["error"])
                times.append(outcome["search_time"])
                explored.append(outcome["explored_nodes_count"])
                lengths.append(outcome["path_length"])
                found_flags.append(outcome["found_solution"])
            time_arr = np.asarray(times, dtype=np.float64)
            results[name] = {
                "found_solution": bool(all(found_flags)),
                "iterations": int(iterations),
                "time": {
                    "average": float(time_arr.mean()),
                    "min": float(time_arr.min()),
                    "max": float(time_arr.max()),
                    "std": float(time_arr.std()),
                },
                "explored_nodes": {
                    "average": float(np.mean(explored)),
                    "min": int(min(explored)),
                    "max": int(max(explored)),
                },
                "path_length": int(lengths[0]),
            }

        found = [n for n in names if results[n]["found_solution"]]
        comparison = {
            "fastest": None,
            "fewest_explored": None,
            "shortest_path": None,
            "path_length_difference": {},
        }
        if found:
            comparison["fastest"] = min(found, key=lambda n: results[n]["time"]["average"])
            comparison["fewest_explored"] = min(found, key=lambda n: results[n]["explored_nodes"]["average"])
            shortest = min(results[n]["path_length"] for n in found)
            comparison["shortest_path"] = min(found, key=lambda n: results[n]["path_length"])
            comparison["path_length_difference"] = {
                n: results[n]["path_length"] - shortest for n in found
            }

        recommendations = self._build_recommendations(results, comparison, found)
        return {
            "success": True,
            "results": results,
            "comparison": comparison,
            "recommendations": recommendations,
            "error": None,
        }

    @staticmethod
    def _build_recommendations(results, comparison, found):
        recs = []
        if not found:
            recs.append("No algorithm found a path; verify that the start and end points are connected.")
            return recs

        shortest = min(results[n]["path_length"] for n in found)
        optimal = [n for n in found if results[n]["path_length"] == shortest]

        if "dfs" in found and results["dfs"]["path_length"] > shortest:
            excess = (results["dfs"]["path_length"] - shortest) / shortest * 100.0
            recs.append(
                f"DFS path is {excess:.1f}% longer than the shortest path; "
                "avoid DFS when path optimality matters."
            )
        if "dfs" in found and "dfs" not in optimal:
            recs.append("DFS is recommended only when any valid path suffices and memory is limited.")
        if "astar" in optimal and "bfs" in optimal:
            if results["astar"]["explored_nodes"]["average"] < results["bfs"]["explored_nodes"]["average"]:
                recs.append(
                    "A* returns an optimal path while exploring fewer nodes than BFS; "
                    "recommended for large or complex mazes."
                )
            else:
                recs.append(
                    "BFS returns an optimal path with comparable exploration; "
                    "suitable for small multi-path mazes."
                )
        best = min(
            optimal,
            key=lambda n: (results[n]["time"]["average"], results[n]["explored_nodes"]["average"]),
        )
        recs.append(f"Recommended algorithm for this maze: {best}")
        if comparison["fastest"] is not None:
            recs.append(f"Fastest measured algorithm: {comparison['fastest']}")
        return recs

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the structural complexity of a maze.

        Complexity score = min(100, 3 * log2(open_cells + 1)
                               * (1 + junction_ratio) * (1 + path_length / open_cells)),
        where junction_ratio = (branch points + dead ends) / open_cells.
        The score grows with maze size and with structural richness.

        Args:
            maze_matrix: numpy.ndarray or nested list.

        Returns:
            dict with keys success, complexity_score, difficulty, path_length,
            branch_points, dead_ends, statistics and error.
        """
        try:
            maze = check_maze_matrix(maze_matrix)
        except ValueError as exc:
            return _error(str(exc))

        open_mask = maze == PATH
        open_cells = int(np.count_nonzero(open_mask))
        if open_cells == 0:
            return _error("Maze has no open cells to evaluate")

        open_int = open_mask.astype(np.int64)
        degree = np.zeros(maze.shape, dtype=np.int64)
        degree[1:, :] += open_int[:-1, :]
        degree[:-1, :] += open_int[1:, :]
        degree[:, 1:] += open_int[:, :-1]
        degree[:, :-1] += open_int[:, 1:]
        degree = degree * open_int

        branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

        first = tuple(int(v) for v in np.argwhere(open_mask)[0])
        dist_from_first = bfs_distances(maze, first)
        far = np.unravel_index(int(np.argmax(dist_from_first)), maze.shape)
        far = (int(far[0]), int(far[1]))
        path_length = int(bfs_distances(maze, far).max())

        junction_ratio = (branch_points + dead_ends) / open_cells
        size_term = math.log2(open_cells + 1)
        structure_term = 1.0 + junction_ratio
        path_term = 1.0 + path_length / open_cells
        score = round(min(100.0, 3.0 * size_term * structure_term * path_term), 2)

        if score < 30:
            difficulty = "easy"
        elif score < 50:
            difficulty = "medium"
        elif score < 70:
            difficulty = "hard"
        else:
            difficulty = "expert"

        return {
            "success": True,
            "complexity_score": float(score),
            "difficulty": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": {
                "rows": int(maze.shape[0]),
                "cols": int(maze.shape[1]),
                "open_cells": open_cells,
                "wall_cells": int(maze.size - open_cells),
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "junction_ratio": float(junction_ratio),
            },
            "error": None,
        }
