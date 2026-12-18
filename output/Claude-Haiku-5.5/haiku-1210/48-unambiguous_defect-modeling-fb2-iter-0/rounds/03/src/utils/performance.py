"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import numpy as np

from config import COMPLEXITY_THRESHOLDS, EXPERT_LEVEL, PATH_VALUE, SUPPORTED_SOLVERS
from path_finder import PathFinder
from utils.grid import (bfs_distances, count_open_regions, open_neighbors,
                        prepare_solver_inputs, to_maze_array)


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self.iterations = 1
        self.algorithms = []
        self.finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run several algorithms repeatedly and build a comparison report.

        Args:
            maze_matrix: Maze array (0 path, 1 wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.
            algorithms: List of at least two of "dfs", "bfs", "astar".
            iterations: Positive number of test iterations per algorithm.

        Returns:
            dict with success, error, algorithms, iterations, time_statistics
            (mean/min/max seconds per algorithm), explored_node_comparison,
            path_length_comparison, solution_found, recommendations (list[str])
            and recommendation (str, the final recommended algorithm line).
        """
        try:
            return self._compare(maze_matrix, start_point, end_point, algorithms, iterations)
        except Exception as exc:  # keep the program alive on unexpected failures
            return self._failure(f"unexpected error during comparison: {exc}")

    @staticmethod
    def _failure(message):
        return {"success": False, "error": message, "recommendations": []}

    def _compare(self, maze_matrix, start_point, end_point, algorithms, iterations):
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._failure("algorithms must be a non-empty list of algorithm names")
        names = []
        for algorithm in algorithms:
            if not isinstance(algorithm, str) or algorithm.lower() not in SUPPORTED_SOLVERS:
                return self._failure(f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar")
            name = algorithm.lower()
            if name not in names:
                names.append(name)
        if len(names) < 2:
            return self._failure("at least two distinct algorithms are required for a comparison")
        if (isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer))
                or iterations < 1):
            return self._failure("iterations must be a positive integer")

        arr, start, end, error = prepare_solver_inputs(maze_matrix, start_point, end_point)
        if error:
            return self._failure(error)

        self.algorithms = names
        self.iterations = int(iterations)
        runs = {name: [] for name in names}
        for _ in range(self.iterations):
            for name in names:
                result = self.finder.solve(name, arr, list(start), list(end))
                if result.get("error"):
                    return self._failure(result["error"])
                runs[name].append(result)

        time_statistics = {}
        explored = {}
        path_lengths = {}
        found = {}
        for name in names:
            samples = runs[name]
            times = [sample["search_time"] for sample in samples]
            time_statistics[name] = {
                "mean": sum(times) / len(times),
                "min": min(times),
                "max": max(times),
            }
            explored[name] = sum(s["explored_nodes_count"] for s in samples) / len(samples)
            found[name] = all(s["found_solution"] for s in samples)
            path_lengths[name] = samples[-1]["path_length"] if found[name] else None

        recommendations = self._recommendations(names, time_statistics, explored, path_lengths, found)
        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "iterations": self.iterations,
            "time_statistics": time_statistics,
            "explored_node_comparison": explored,
            "path_length_comparison": path_lengths,
            "solution_found": found,
            "recommendations": recommendations,
            "recommendation": recommendations[-1],
        }

    @staticmethod
    def _recommendations(names, time_statistics, explored, path_lengths, found):
        found_names = [name for name in names if found[name]]
        if not found_names:
            return ["No algorithm found a path between the start and end points; check maze connectivity."]

        recs = []
        fastest = min(found_names, key=lambda n: time_statistics[n]["mean"])
        fewest = min(found_names, key=lambda n: explored[n])
        shortest = min(path_lengths[n] for n in found_names)
        optimal = [n for n in found_names if path_lengths[n] == shortest]
        recs.append(f"Fastest average search time: {fastest} ({time_statistics[fastest]['mean']:.6f} s)")
        recs.append(f"Fewest explored nodes: {fewest} ({explored[fewest]:.1f} nodes on average)")
        recs.append(f"Shortest path length: {shortest} nodes (found by {', '.join(optimal)})")
        for name in found_names:
            if path_lengths[name] > shortest:
                recs.append(f"{name} path is {path_lengths[name] - shortest} nodes longer than the shortest path")
        for name in names:
            if not found[name]:
                recs.append(f"{name} did not find a path")

        if "astar" in optimal:
            choice, reason = "astar", "optimal path with heuristic-guided search"
        elif "bfs" in optimal:
            choice, reason = "bfs", "optimal path; explores more nodes than astar"
        else:
            choice = min(optimal, key=lambda n: time_statistics[n]["mean"])
            reason = "fastest of the compared algorithms that returned a path"
        recs.append(f"Recommended algorithm: {choice} ({reason})")
        return recs

    def evaluate_complexity(self, maze_matrix):
        """Compute structural statistics and a complexity score for a maze.

        The score is: path_length + 0.5 * (branch_points + dead_ends) + 0.1 * open_cells,
        where path_length is the BFS node count between the first open cell and
        the farthest reachable cell from it.

        Returns:
            dict with success, error, complexity_score, path_length, branch_points,
            dead_ends, difficulty_level, open_cells, connected_regions and shape.
        """
        try:
            return self._evaluate(maze_matrix)
        except Exception as exc:  # keep the program alive on unexpected failures
            return {"success": False, "error": f"unexpected error during complexity evaluation: {exc}"}

    def _evaluate(self, maze_matrix):
        arr, error = to_maze_array(maze_matrix)
        if error:
            return {"success": False, "error": error}
        open_mask = arr == PATH_VALUE
        open_cells = int(np.count_nonzero(open_mask))
        if open_cells == 0:
            return {"success": False, "error": "maze has no open cells"}

        first = np.argwhere(open_mask)[0]
        start = (int(first[0]), int(first[1]))
        distances = bfs_distances(arr, start)
        farthest = max(distances, key=distances.get)
        path_result = self.finder.solve("bfs", arr, list(start), list(farthest))
        path_length = int(path_result["path_length"])

        branch_points = 0
        dead_ends = 0
        for row, col in np.argwhere(open_mask):
            degree = sum(1 for _ in open_neighbors(arr, (int(row), int(col))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        score = path_length + 0.5 * (branch_points + dead_ends) + 0.1 * open_cells
        score = round(float(score), 2)
        level = EXPERT_LEVEL
        for limit, label in COMPLEXITY_THRESHOLDS:
            if score < limit:
                level = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": level,
            "open_cells": open_cells,
            "connected_regions": count_open_regions(arr),
            "shape": [int(arr.shape[0]), int(arr.shape[1])],
        }
