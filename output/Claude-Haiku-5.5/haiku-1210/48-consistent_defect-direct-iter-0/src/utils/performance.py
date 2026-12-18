"""Algorithm performance comparison and maze complexity evaluation."""

import statistics
import tracemalloc
from collections import deque

import numpy as np

from algorithms import bfs_solver
from algorithms.common import (check_search_inputs, is_inside, normalize_name,
                               open_neighbors, parse_point)
from config import (DEFAULT_ITERATIONS, DIFFICULTY_THRESHOLDS, MAX_ITERATIONS,
                    PATH_VALUE, SOLVING_ALGORITHMS)
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V): visited matrix plus explicit stack and neighbour lists "
           "(auxiliary memory grows with search depth; typically low)",
    "bfs": "O(V): visited matrix, FIFO queue and parent map (memory grows with the "
           "wavefront size)",
    "astar": "O(V): visited set, open priority queue, g-score and parent maps "
             "(memory grows with the frontier of promising nodes)",
}


class PerformanceAnalyzer:
    """Compares solvers and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self._path_finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms, iterations=DEFAULT_ITERATIONS):
        """Benchmark algorithms on one maze.

        Returns:
            dict with success, error, results (per-algorithm statistics),
            space_complexity, comparison, recommendations (list[str]).
        """
        report = {"success": False, "error": None, "results": {},
                  "space_complexity": {}, "comparison": {}, "recommendations": []}
        names, error = self._validate_arguments(algorithms, iterations)
        if error:
            return self._fail(report, error)
        error, start, end = check_search_inputs(maze_matrix, start_point, end_point)
        if error:
            return self._fail(report, error)

        for name in names:
            stats, error = self._measure(name, maze_matrix, start, end, iterations)
            if error:
                return self._fail(report, error)
            report["results"][name] = stats
            report["space_complexity"][name] = SPACE_COMPLEXITY[name]

        report["comparison"] = self._compare(report["results"])
        report["recommendations"] = self._recommend(report["results"], report["comparison"])
        report["success"] = True
        return report

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Score the complexity of a maze.

        The complexity score is 100 * (path_length + branch_points + dead_ends)
        / total_cells, so it reflects how densely the maze's structure fills
        its area: small, intricate mazes score higher than large, sparse ones.

        Returns:
            dict with success, error, complexity_score, difficulty, statistics
            (path_length, branch_points, dead_ends, open_cells, total_cells,
            start_point, end_point).
        """
        report = {"success": False, "error": None, "complexity_score": None,
                  "difficulty": None, "statistics": {}}
        validation = MazeValidator_validate(maze_matrix)
        if not validation["valid"]:
            return self._fail(report, "Invalid maze: " + validation["error_message"])

        open_cells = [(int(r), int(c)) for r, c in np.argwhere(maze_matrix == PATH_VALUE)]
        if not open_cells:
            return self._fail(report, "maze contains no path cells")

        if start_point is None:
            start = open_cells[0]
        else:
            try:
                start = parse_point(start_point, "start_point")
            except ValueError as exc:
                return self._fail(report, str(exc))
            if not is_inside(maze_matrix.shape, start) or maze_matrix[start] != PATH_VALUE:
                return self._fail(report, f"start_point {list(start)} must be an open cell inside the maze")

        if end_point is None:
            distances = _bfs_distances(maze_matrix, start)
            end = max(distances, key=lambda cell: distances[cell])
            path_length = distances[end] + 1
        else:
            try:
                end = parse_point(end_point, "end_point")
            except ValueError as exc:
                return self._fail(report, str(exc))
            if not is_inside(maze_matrix.shape, end) or maze_matrix[end] != PATH_VALUE:
                return self._fail(report, f"end_point {list(end)} must be an open cell inside the maze")
            result = bfs_solver.solve(maze_matrix, list(start), list(end))
            if result["error"]:
                return self._fail(report, result["error"])
            if not result["found_solution"]:
                return self._fail(report, "end_point is not reachable from start_point")
            path_length = result["path_length"]

        branch_points = 0
        dead_ends = 0
        for row, col in open_cells:
            degree = len(open_neighbors(maze_matrix, row, col))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        total_cells = int(maze_matrix.size)
        score = round(100.0 * (path_length + branch_points + dead_ends) / total_cells, 2)
        difficulty = "Easy"
        for threshold, label in DIFFICULTY_THRESHOLDS:
            if score >= threshold:
                difficulty = label
                break

        report.update(
            success=True,
            complexity_score=score,
            difficulty=difficulty,
            statistics={
                "path_length": int(path_length),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": len(open_cells),
                "total_cells": total_cells,
                "start_point": list(start),
                "end_point": list(end),
            },
        )
        return report

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _validate_arguments(algorithms, iterations):
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            return None, "algorithms must be a non-empty list of algorithm names"
        names = []
        for algorithm in algorithms:
            name = normalize_name(algorithm, SOLVING_ALGORITHMS)
            if name is None:
                return None, (f"Unsupported algorithm {algorithm!r}; choose from "
                              f"{SOLVING_ALGORITHMS}")
            if name not in names:
                names.append(name)
        if (isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer))
                or not 1 <= iterations <= MAX_ITERATIONS):
            return None, f"iterations must be an integer between 1 and {MAX_ITERATIONS}"
        return names, None

    def _measure(self, name, maze_matrix, start, end, iterations):
        times, explored, lengths, founds = [], [], [], []
        for _ in range(iterations):
            result = self._path_finder.solve(name, maze_matrix, list(start), list(end))
            if result["error"]:
                return None, result["error"]
            times.append(result["search_time"])
            explored.append(result["explored_nodes_count"])
            lengths.append(result["path_length"])
            founds.append(result["found_solution"])
        peak = self._peak_memory(name, maze_matrix, start, end)
        return {
            "found_solution": all(founds),
            "avg_search_time": statistics.mean(times),
            "min_search_time": min(times),
            "max_search_time": max(times),
            "std_search_time": statistics.pstdev(times),
            "avg_explored_nodes": statistics.mean(explored),
            "path_length": lengths[-1],
            "peak_memory_bytes": peak,
            "iterations": len(times),
        }, None

    def _peak_memory(self, name, maze_matrix, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self._path_finder.solve(name, maze_matrix, list(start), list(end))
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _compare(results):
        comparison = {
            "time_comparison": {n: s["avg_search_time"] for n, s in results.items()},
            "explored_nodes_comparison": {n: s["avg_explored_nodes"] for n, s in results.items()},
            "path_length_comparison": {n: s["path_length"] for n, s in results.items()},
            "fastest": None,
            "fewest_explored": None,
            "shortest_path_length": None,
            "shortest_path_algorithms": [],
            "astar_to_bfs_explored_ratio": None,
        }
        found = {n: s for n, s in results.items() if s["found_solution"]}
        if not found:
            return comparison
        comparison["fastest"] = min(found, key=lambda n: found[n]["avg_search_time"])
        comparison["fewest_explored"] = min(found, key=lambda n: found[n]["avg_explored_nodes"])
        shortest = min(s["path_length"] for s in found.values())
        comparison["shortest_path_length"] = shortest
        comparison["shortest_path_algorithms"] = [n for n in found if found[n]["path_length"] == shortest]
        if "astar" in found and "bfs" in found and found["bfs"]["avg_explored_nodes"] > 0:
            ratio = found["astar"]["avg_explored_nodes"] / found["bfs"]["avg_explored_nodes"]
            comparison["astar_to_bfs_explored_ratio"] = round(ratio, 4)
        return comparison

    @staticmethod
    def _recommend(results, comparison):
        found = {n: s for n, s in results.items() if s["found_solution"]}
        if not found:
            return ["No compared algorithm found a path; check that the start and end "
                    "points are connected."]
        recs = []
        recs.append(f"Fastest average search: {comparison['fastest']} "
                    f"({found[comparison['fastest']]['avg_search_time']:.6f} s).")
        shortest = comparison["shortest_path_length"]
        recs.append(f"Shortest path length is {shortest} cells, found by: "
                    f"{', '.join(comparison['shortest_path_algorithms'])}. "
                    "BFS and A* guarantee an optimal path; DFS does not.")
        ratio = comparison["astar_to_bfs_explored_ratio"]
        if ratio is not None:
            reduction = (1.0 - ratio) * 100.0
            if ratio <= 0.8:
                recs.append(f"A* explored {reduction:.1f}% fewer nodes than BFS here; "
                            "prefer A* for larger or complex mazes where an optimal path is needed.")
            else:
                recs.append(f"A* explored only {reduction:.1f}% fewer nodes than BFS on this "
                            "maze; BFS is simple and sufficient for small or open mazes.")
        if "bfs" in found:
            recs.append("Use BFS when the shortest path must be guaranteed in mazes with "
                        "multiple routes; its memory grows with the search wavefront.")
        if "dfs" in found:
            if found["dfs"]["path_length"] > shortest:
                recs.append(f"DFS path ({found['dfs']['path_length']} cells) is longer than the "
                            f"optimal {shortest}; use DFS only when any path is acceptable "
                            "and memory is tight.")
            else:
                recs.append("DFS happened to find an optimal-length path here, which is not "
                            "guaranteed in general.")
        return recs

    @staticmethod
    def _fail(report, message):
        report["success"] = False
        report["error"] = message
        return report


def MazeValidator_validate(maze_matrix):
    """Lazy wrapper to avoid a module-level import cycle in type checkers."""
    from maze_validator import MazeValidator
    return MazeValidator().validate(maze_matrix)


def _bfs_distances(maze_matrix, start):
    """Return a dict mapping each reachable cell to its BFS distance from start."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbour in open_neighbors(maze_matrix, *current):
            if neighbour not in distances:
                distances[neighbour] = distances[current] + 1
                queue.append(neighbour)
    return distances
