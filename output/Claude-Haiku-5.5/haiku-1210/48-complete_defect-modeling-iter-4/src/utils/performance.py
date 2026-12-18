"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.bfs_solver import BFSSolver
from maze_utils import OPEN, bfs_distances, parse_point, validate_maze_matrix
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compare pathfinding algorithms on the same maze.

    Attributes:
        algorithms: default list of algorithm names.
        iterations: default number of repetitions per algorithm.
    """

    DEFAULT_ALGORITHMS = ["dfs", "bfs", "astar"]

    def __init__(self, algorithms=None, iterations=3):
        self.algorithms = list(algorithms) if algorithms else list(self.DEFAULT_ALGORITHMS)
        self.iterations = iterations
        self.path_finder = PathFinder()

    @staticmethod
    def _failure(message):
        return {"success": False, "error": message, "time_statistics": {},
                "explored_node_comparison": {}, "path_length_comparison": {},
                "recommendations": [], "report": ""}

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None,
                           iterations=None):
        """Run each algorithm several times and compare the results.

        Returns:
            dict with success, error, time_statistics, explored_node_comparison,
            path_length_comparison, found_solution, recommendations (list[str]),
            and report (human readable text).
        """
        if algorithms is None:
            algorithms = self.algorithms
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not algorithms:
            return self._failure("At least one algorithm must be specified.")
        if iterations is None:
            iterations = self.iterations
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                or iterations < 1:
            return self._failure(f"iterations must be a positive integer, got {iterations!r}.")

        names = []
        for algo in algorithms:
            if not isinstance(algo, str) or algo.lower() not in PathFinder.SOLVERS:
                return self._failure(f"Unknown algorithm {algo!r}; choose from "
                                     f"{sorted(PathFinder.SOLVERS)}.")
            names.append(algo.lower())

        arr, error = validate_maze_matrix(maze_matrix)
        if error:
            return self._failure(error)

        time_stats, explored, lengths, found_map = {}, {}, {}, {}
        for name in names:
            times, counts, path_lens = [], [], []
            found_all = True
            for _ in range(int(iterations)):
                res = self.path_finder.solve(name, arr, start_point, end_point)
                if res["error"]:
                    return self._failure(res["error"])
                found_all = found_all and res["found_solution"]
                times.append(res["search_time"])
                counts.append(res["explored_nodes_count"])
                path_lens.append(res["path_length"])
            time_stats[name] = {"average": float(np.mean(times)), "min": float(np.min(times)),
                                "max": float(np.max(times))}
            explored[name] = float(np.mean(counts))
            lengths[name] = int(path_lens[-1])
            found_map[name] = found_all

        recommendations = self._recommend(time_stats, explored, lengths, found_map)
        report = self._format_report(names, int(iterations), time_stats, explored,
                                     lengths, recommendations)
        return {
            "success": True,
            "error": None,
            "iterations": int(iterations),
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found_map,
            "recommendations": recommendations,
            "report": report,
        }

    @staticmethod
    def _recommend(time_stats, explored, lengths, found_map):
        recs = []
        found = [n for n in lengths if found_map[n]]
        if not found:
            recs.append("No algorithm found a path; check that start and end are connected.")
            return recs
        fastest = min(found, key=lambda n: time_stats[n]["average"])
        recs.append(f"'{fastest}' has the lowest average search time "
                    f"({time_stats[fastest]['average']:.6f}s).")
        least = min(found, key=lambda n: explored[n])
        recs.append(f"'{least}' explores the fewest nodes on average "
                    f"({explored[least]:.1f}).")
        shortest = min(lengths[n] for n in found)
        optimal = [n for n in found if lengths[n] == shortest]
        recs.append(f"Shortest path length {shortest} found by: {', '.join(optimal)}.")
        if any(n in optimal for n in ("bfs", "astar")):
            recs.append("Use BFS or A* when the shortest path is required; "
                        "A* is preferred for large or complex mazes.")
        if "dfs" in found and "dfs" not in optimal:
            recs.append("DFS is memory-light but does not guarantee the shortest path.")
        return recs

    @staticmethod
    def _format_report(names, iterations, time_stats, explored, lengths, recommendations):
        lines = [f"Performance comparison ({iterations} iteration(s))",
                 "-" * 52,
                 f"{'algorithm':<10}{'avg time (s)':>16}{'explored':>12}{'path length':>14}"]
        for name in names:
            lines.append(f"{name:<10}{time_stats[name]['average']:>16.6f}"
                         f"{explored[name]:>12.1f}{lengths[name]:>14d}")
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"  - {rec}" for rec in recommendations)
        return "\n".join(lines)


class ComplexityEvaluator:
    """Evaluate the complexity of a maze.

    Score (0-100) = 100 * (0.5*path_factor + 0.25*branch_factor + 0.25*dead_factor), where
    each factor is a ratio to the number of open cells N, clipped to [0, 1]:
        path_factor   = min(1, 4 * path_length / N)
        branch_factor = min(1, 10 * branch_points / N)
        dead_factor   = min(1, 10 * dead_ends / N)

    Attributes:
        maze_matrix: maze being evaluated (uint8 array) or None.
    """

    def __init__(self):
        self.maze_matrix = None

    @staticmethod
    def _failure(message):
        return {"success": False, "error": message, "complexity_score": 0.0,
                "path_length": 0, "branch_points": 0, "dead_ends": 0,
                "difficulty_level": None}

    @staticmethod
    def _difficulty(score):
        if score < 25:
            return "easy"
        if score < 50:
            return "medium"
        if score < 75:
            return "hard"
        return "expert"

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Compute complexity metrics for a maze.

        If start/end are omitted, the first open cell and the cell farthest
        from it are used.

        Returns:
            dict with success, error, complexity_score, path_length,
            branch_points, dead_ends, difficulty_level, open_cells.
        """
        arr, error = validate_maze_matrix(maze_matrix)
        if error:
            return self._failure(error)
        self.maze_matrix = arr
        open_mask = arr == OPEN
        if not np.any(open_mask):
            return self._failure("Maze contains no open cells.")

        if start_point is None:
            first = np.argwhere(open_mask)[0]
            start = (int(first[0]), int(first[1]))
        else:
            start, error = parse_point(start_point, arr.shape, "Start point")
            if error:
                return self._failure(error)
        if end_point is None:
            distances = bfs_distances(arr, start)
            end = max(distances, key=lambda node: distances[node])
        else:
            end, error = parse_point(end_point, arr.shape, "End point")
            if error:
                return self._failure(error)

        search = BFSSolver().solve(arr, list(start), list(end))
        if search["error"]:
            return self._failure(search["error"])
        if not search["found_solution"]:
            return self._failure("No path between start and end; cannot evaluate complexity.")

        open_int = open_mask.astype(np.int32)
        padded = np.pad(open_int, 1)
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_points = int(np.sum(open_mask & (degree >= 3)))
        dead_ends = int(np.sum(open_mask & (degree == 1)))
        n_open = int(np.sum(open_mask))
        path_length = int(search["path_length"])

        path_factor = min(1.0, 4.0 * path_length / n_open)
        branch_factor = min(1.0, 10.0 * branch_points / n_open)
        dead_factor = min(1.0, 10.0 * dead_ends / n_open)
        score = round(100.0 * (0.5 * path_factor + 0.25 * branch_factor
                               + 0.25 * dead_factor), 2)
        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": self._difficulty(score),
            "open_cells": n_open,
        }
