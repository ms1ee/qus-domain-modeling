"""Algorithm performance comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import bfs_farthest, check_maze_matrix, count_open_components
from config import (
    DEFAULT_ITERATIONS,
    DIFFICULTY_EASY_MAX,
    DIFFICULTY_MEDIUM_MAX,
    PATH_VALUE,
    SUPPORTED_SOLVERS,
)
from path_finder import PathFinder

SPACE_NOTES = {
    "dfs": "O(V) worst case for the stack; usually the smallest footprint",
    "bfs": "O(V) for the queue and parent map (widest frontier)",
    "astar": "O(V) for the open set, g-scores and parent map",
}


class PerformanceAnalyzer:
    """Runs and compares pathfinding algorithms on a single maze."""

    def __init__(self):
        self.iterations = DEFAULT_ITERATIONS
        self.algorithms = []
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None,
                           iterations=None):
        """Benchmark the given algorithms and return a performance report dict.

        Keys: success, error, algorithms, iterations, time_statistics,
        explored_node_comparison, path_length_comparison, found_solution,
        space_complexity, recommendations.
        """
        try:
            check_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        if algorithms is None:
            algorithms = list(SUPPORTED_SOLVERS)
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._error("algorithms must be a non-empty list of algorithm names")
        names = []
        for name in algorithms:
            key = str(name).lower()
            if key not in SUPPORTED_SOLVERS:
                return self._error(
                    "Unsupported algorithm %r; choose from %s" % (name, list(SUPPORTED_SOLVERS))
                )
            if key not in names:
                names.append(key)

        if iterations is None:
            iterations = DEFAULT_ITERATIONS
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                or iterations < 1:
            return self._error("iterations must be a positive integer")
        iterations = int(iterations)

        self.algorithms = names
        self.iterations = iterations

        time_stats, explored, lengths, found, space = {}, {}, {}, {}, {}
        for name in names:
            times, counts, last = [], [], None
            for _ in range(iterations):
                outcome = self._finder.solve(name, maze_matrix, start_point, end_point)
                if outcome["error"]:
                    return self._error(outcome["error"])
                times.append(outcome["search_time"])
                counts.append(outcome["explored_nodes_count"])
                last = outcome
            time_stats[name] = {
                "mean": float(np.mean(times)),
                "min": float(np.min(times)),
                "max": float(np.max(times)),
                "std": float(np.std(times)),
            }
            explored[name] = float(np.mean(counts))
            lengths[name] = int(last["path_length"])
            found[name] = bool(last["found_solution"])
            space[name] = self._measure_memory(name, maze_matrix, start_point, end_point)

        ratio = None
        if "astar" in explored and "bfs" in explored and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]

        recommendations = self._build_recommendations(names, time_stats, explored, lengths, found)
        result = {
            "success": True,
            "error": "",
            "algorithms": names,
            "iterations": iterations,
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "space_complexity": space,
            "astar_to_bfs_explored_ratio": ratio,
            "recommendations": recommendations,
        }
        result["report_text"] = self.format_report(result)
        return result

    def _measure_memory(self, name, maze_matrix, start_point, end_point):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self._finder.solve(name, maze_matrix, start_point, end_point)
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()
        return {"peak_memory_bytes": int(peak), "complexity": SPACE_NOTES[name]}

    @staticmethod
    def _build_recommendations(names, time_stats, explored, lengths, found):
        recs = []
        solved = [n for n in names if found[n]]
        if not solved:
            return ["No algorithm found a path between the given points; check that both are open and connected."]

        shortest = min(lengths[n] for n in solved)
        optimal = [n for n in solved if lengths[n] == shortest]
        recs.append("Shortest path observed: %d cells; optimal algorithm(s): %s."
                    % (shortest, ", ".join(n.upper() for n in optimal)))
        if "bfs" in optimal:
            recs.append("BFS guarantees the shortest path; choose it for multi-path mazes where optimality matters.")
        if "astar" in optimal:
            recs.append("A* also returns an optimal path; prefer it for larger or more complex mazes where the heuristic prunes the search.")
        if "dfs" in solved and "dfs" not in optimal:
            recs.append("DFS returned a path of %d cells, longer than the optimal %d; use DFS only when any valid path is acceptable."
                        % (lengths["dfs"], shortest))
        if "dfs" in solved:
            recs.append("DFS keeps only the active stack, so it has a low memory footprint for single-path problems.")
        if "bfs" in solved and "astar" in solved and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio <= 0.8:
                recs.append("A* explored %.0f%% of the nodes BFS explored; A* is the more efficient choice for this maze."
                            % (ratio * 100))
            elif ratio >= 1.0:
                recs.append("A* explored as many or more nodes than BFS on this maze; BFS is adequate for small or open mazes.")
        fastest = min(solved, key=lambda n: time_stats[n]["mean"])
        recs.append("Fastest measured algorithm on this maze: %s (mean %.6f s)."
                    % (fastest.upper(), time_stats[fastest]["mean"]))
        return recs

    @staticmethod
    def format_report(result):
        """Render a performance comparison result as human-readable text."""
        if not result.get("success"):
            return "Performance comparison failed: %s" % result.get("error", "")
        lines = ["Performance comparison (%d iteration(s))" % result["iterations"]]
        lines.append("%-8s %-12s %-12s %-12s %-10s %-10s" %
                     ("algo", "mean(s)", "min(s)", "max(s)", "explored", "length"))
        for name in result["algorithms"]:
            stats = result["time_statistics"][name]
            lines.append("%-8s %-12.6f %-12.6f %-12.6f %-10.1f %-10d" % (
                name.upper(), stats["mean"], stats["min"], stats["max"],
                result["explored_node_comparison"][name],
                result["path_length_comparison"][name]))
        lines.append("Recommendations:")
        lines.extend("  - " + text for text in result["recommendations"])
        return "\n".join(lines)

    def _error(self, message):
        return {
            "success": False,
            "error": message,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "space_complexity": {},
            "astar_to_bfs_explored_ratio": None,
            "recommendations": [],
        }


class ComplexityEvaluator:
    """Scores maze complexity from path coverage and junction statistics.

    complexity_score = 100 * path_length / open_cells, so the score is the
    share of open cells lying on the solution path. Branch points are open
    cells with 3+ open neighbours; dead ends have exactly one.
    """

    def __init__(self):
        self.complexity_score = 0.0

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Return dict with complexity_score, path_length, branch_points,
        dead_ends, difficulty_level and supporting details."""
        try:
            check_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        open_mask = (maze_matrix == PATH_VALUE).astype(np.int32)
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            return self._error("maze has no open cells")

        if start_point is None:
            first = np.argwhere(open_mask == 1)[0]
            start = (int(first[0]), int(first[1]))
        else:
            start = self._as_tuple(start_point)
        if end_point is None:
            end, _ = bfs_farthest(maze_matrix, start)
        else:
            end = self._as_tuple(end_point)

        try:
            outcome = BFSSolver().solve(maze_matrix, list(start), list(end))
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))
        if not outcome.found:
            return self._error("end point is not reachable from start point")

        padded = np.pad(open_mask, 1)
        neighbours = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                      + padded[1:-1, :-2] + padded[1:-1, 2:])
        is_open = open_mask == 1
        dead_ends = int(np.sum(is_open & (neighbours == 1)))
        branch_points = int(np.sum(is_open & (neighbours >= 3)))

        score = 100.0 * outcome.path_length / open_cells
        self.complexity_score = round(score, 2)
        return {
            "success": True,
            "error": "",
            "complexity_score": self.complexity_score,
            "path_length": int(outcome.path_length),
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_cells,
            "regions": count_open_components(maze_matrix),
            "maze_shape": tuple(int(v) for v in maze_matrix.shape),
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "difficulty_level": self._difficulty(self.complexity_score),
        }

    @staticmethod
    def _as_tuple(point):
        return int(point[0]), int(point[1])

    @staticmethod
    def _difficulty(score):
        if score < DIFFICULTY_EASY_MAX:
            return "easy"
        if score < DIFFICULTY_MEDIUM_MAX:
            return "medium"
        return "hard"

    def _error(self, message):
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "regions": 0,
            "maze_shape": None,
            "start_point": None,
            "end_point": None,
            "difficulty_level": "unknown",
        }
