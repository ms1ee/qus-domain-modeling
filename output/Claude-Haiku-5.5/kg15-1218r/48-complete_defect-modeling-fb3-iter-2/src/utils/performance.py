"""Algorithm performance comparison and maze complexity evaluation."""

import statistics

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.search_utils import parse_point
from maze_validator import MazeValidator
from path_finder import PathFinder

DIFFICULTY_THRESHOLDS = (
    (30.0, "Easy"),
    (55.0, "Medium"),
    (80.0, "Hard"),
)
DIFFICULTY_TOP_LABEL = "Very Hard"


class PerformanceAnalyzer:
    """Runs and compares pathfinding algorithms on a maze."""

    def __init__(self, default_iterations=3):
        self.iterations = default_iterations
        self.pathfinder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Compare algorithms over several iterations.

        Returns a dict with keys: success, error, found_solution,
        time_statistics, nodes_explored_comparison, path_length_comparison,
        recommendations (list[str]), report (str).
        """
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) < 2:
            return self._failure("algorithms must be a list with at least two algorithms")
        if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
            return self._failure("iterations must be a positive integer")
        names = []
        for algo in algorithms:
            key = algo.lower() if isinstance(algo, str) else None
            if key not in PathFinder.SUPPORTED_ALGORITHMS:
                return self._failure(f"Unsupported algorithm {algo!r}")
            names.append(key)

        time_stats, explored_cmp, length_cmp, found_map = {}, {}, {}, {}
        for algo in names:
            times, explored, lengths, found_all = [], [], [], True
            for _ in range(iterations):
                result = self.pathfinder.solve(algo, maze_matrix, start_point, end_point)
                if result["error"]:
                    return self._failure(f"{algo}: {result['error']}")
                times.append(result["search_time"])
                explored.append(result["explored_nodes_count"])
                lengths.append(result["path_length"])
                found_all = found_all and result["found_solution"]
            time_stats[algo] = {
                "mean": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "stdev": statistics.pstdev(times),
            }
            explored_cmp[algo] = int(round(statistics.mean(explored)))
            length_cmp[algo] = lengths[-1] if found_all else None
            found_map[algo] = found_all

        recommendations = self._recommend(names, time_stats, explored_cmp, length_cmp)
        report = self._format_report(names, iterations, time_stats, explored_cmp, length_cmp,
                                     recommendations)
        return {
            "success": True,
            "error": None,
            "iterations": iterations,
            "found_solution": found_map,
            "time_statistics": time_stats,
            "nodes_explored_comparison": explored_cmp,
            "path_length_comparison": length_cmp,
            "recommendations": recommendations,
            "report": report,
        }

    @staticmethod
    def _recommend(names, time_stats, explored, lengths):
        """Produce human-readable algorithm recommendations."""
        recs = []
        valid = [a for a in names if lengths[a] is not None]
        if not valid:
            return ["No algorithm found a path; verify that the maze is connected"]
        fastest = min(valid, key=lambda a: time_stats[a]["mean"])
        recs.append(f"Fastest on average: {fastest} "
                    f"({time_stats[fastest]['mean']:.6f} s)")
        fewest = min(valid, key=lambda a: explored[a])
        recs.append(f"Explores the fewest nodes: {fewest} ({explored[fewest]} nodes)")
        shortest = min(lengths[a] for a in valid)
        optimal = [a for a in valid if lengths[a] == shortest]
        recs.append(f"Shortest path length {shortest} found by: {', '.join(optimal)}")
        non_optimal = [a for a in valid if a not in optimal]
        if non_optimal:
            recs.append(f"Not optimal on this maze: {', '.join(non_optimal)}; "
                        f"prefer {optimal[0]} when the shortest path is required")
        if "astar" in valid and "bfs" in valid and explored["bfs"] > 0:
            saving = 100.0 * (1 - explored["astar"] / explored["bfs"])
            recs.append(f"A* explores {saving:.1f}% fewer nodes than BFS")
        recs.append("Use DFS for low-memory single-path search, BFS for guaranteed shortest "
                    "paths in simple graphs, and A* for large or complex mazes")
        return recs

    @staticmethod
    def _format_report(names, iterations, time_stats, explored, lengths, recommendations):
        """Create a plain-text comparison report."""
        lines = [f"Algorithm performance comparison ({iterations} iteration(s))", ""]
        lines.append(f"{'Algorithm':<10}{'Mean time (s)':>16}{'Explored':>12}{'Path length':>14}")
        for algo in names:
            length = lengths[algo] if lengths[algo] is not None else "not found"
            lines.append(f"{algo:<10}{time_stats[algo]['mean']:>16.6f}"
                         f"{explored[algo]:>12}{str(length):>14}")
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recommendations)
        return "\n".join(lines)

    @staticmethod
    def _failure(message):
        """Build a failure result."""
        return {"success": False, "error": message, "iterations": 0,
                "found_solution": {}, "time_statistics": {},
                "nodes_explored_comparison": {}, "path_length_comparison": {},
                "recommendations": [], "report": ""}


class ComplexityEvaluator:
    """Evaluates structural complexity of a maze.

    complexity_score (0-100) = 100 * (0.5 * path term + 0.25 * branch term
    + 0.25 * dead-end term), where each term is a clamped density relative to
    the number of open cells.
    """

    def __init__(self, name="ComplexityEvaluator"):
        self.name = name

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Return a dict with complexity_score, path_length, branch_point_count,
        dead_end_count, difficulty_level and open_cell_count (plus success/error)."""
        validation = MazeValidator().validate(maze_matrix)
        if not validation["valid"]:
            return self._failure("Invalid maze: " + "; ".join(validation["errors"]))
        arr = np.asarray(maze_matrix)
        walkable = arr == 0
        open_count = int(walkable.sum())
        if open_count == 0:
            return self._failure("Maze contains no open cells")

        try:
            if start_point is None:
                start = tuple(int(v) for v in np.argwhere(walkable)[0])
            else:
                start = parse_point(start_point, arr.shape, "start")
            if end_point is None:
                end = tuple(int(v) for v in np.argwhere(walkable)[-1])
            else:
                end = parse_point(end_point, arr.shape, "end")
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))
        if not walkable[start] or not walkable[end]:
            return self._failure("Start or end point is a wall")

        path_result = BFSSolver().solve(arr, list(start), list(end))
        path_length = path_result["path_length"] if path_result["found_solution"] else 0

        padded = np.pad(walkable.astype(np.int32), 1)
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])
        open_degrees = degree[walkable]
        branch_count = int(np.count_nonzero(open_degrees >= 3))
        dead_end_count = int(np.count_nonzero(open_degrees == 1))

        path_term = min(1.0, (path_length / open_count) * 4.0)
        branch_term = min(1.0, (branch_count / open_count) * 6.0)
        dead_term = min(1.0, (dead_end_count / open_count) * 8.0)
        score = 100.0 * (0.5 * path_term + 0.25 * branch_term + 0.25 * dead_term)
        score = float(max(0.0, min(100.0, score)))

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": int(path_length),
            "branch_point_count": branch_count,
            "dead_end_count": dead_end_count,
            "open_cell_count": open_count,
            "difficulty_level": self._difficulty(score),
        }

    @staticmethod
    def _difficulty(score):
        """Map a complexity score to a difficulty label."""
        for threshold, label in DIFFICULTY_THRESHOLDS:
            if score < threshold:
                return label
        return DIFFICULTY_TOP_LABEL

    @staticmethod
    def _failure(message):
        """Build a failure result."""
        return {"success": False, "error": message, "complexity_score": 0.0,
                "path_length": 0, "branch_point_count": 0, "dead_end_count": 0,
                "open_cell_count": 0, "difficulty_level": None}
