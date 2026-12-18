"""Algorithm performance comparison and maze complexity evaluation."""

import time  # noqa: F401  (kept for timing extensions)

import numpy as np

from config import (
    COMPLEXITY_SCALE,
    COMPLEXITY_WEIGHTS,
    DIFFICULTY_EXPERT,
    DIFFICULTY_LEVELS,
    MAX_ITERATIONS,
    PATH,
    SOLVER_ALGORITHMS,
    normalize_algorithm_name,
)
from maze_validator import (
    bfs_distances,
    get_open_neighbors,
    normalize_maze,
    validate_open_point,
)
from path_finder import PathFinder


def _mean(values):
    return float(sum(values) / len(values)) if values else 0.0


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        """Create an analyzer.

        Args:
            path_finder: Optional PathFinder instance (default: new PathFinder).
        """
        self._finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: [row, column] start.
            end_point: [row, column] end.
            algorithms: List of algorithm names, e.g. ["dfs", "bfs", "astar"].
            iterations: Number of repeated runs per algorithm (1..MAX_ITERATIONS).

        Returns:
            dict with success, error, iterations, results (per algorithm),
            time_comparison / time_ranking, explored_comparison / explored_ranking,
            path_length_comparison / path_length_ranking, recommendations (list[str])
            and report (str).
        """
        failure = {
            "success": False,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "recommendations": [],
            "report": "",
        }
        try:
            maze = normalize_maze(maze_matrix)
            start = validate_open_point(maze, start_point, "start_point")
            end = validate_open_point(maze, end_point, "end_point")
        except (TypeError, ValueError) as exc:
            return dict(failure, error=str(exc), iterations=iterations)

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            return dict(failure, error="iterations must be an integer", iterations=iterations)
        iterations = int(iterations)
        if not 1 <= iterations <= MAX_ITERATIONS:
            return dict(failure, error=f"iterations must be between 1 and {MAX_ITERATIONS}", iterations=iterations)

        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return dict(failure, error="algorithms must be a non-empty list of algorithm names", iterations=iterations)
        names = []
        for name in algorithms:
            key = normalize_algorithm_name(name)
            if key not in SOLVER_ALGORITHMS:
                return dict(failure, error=f"unsupported algorithm {name!r}; choose from dfs, bfs, astar",
                            iterations=iterations)
            if key not in names:
                names.append(key)

        results = {}
        for name in names:
            times, explored, lengths = [], [], []
            all_found = True
            for _ in range(iterations):
                res = self._finder.solve(name, maze, list(start), list(end))
                if res.get("error"):
                    return dict(failure, error=res["error"], iterations=iterations)
                times.append(res["search_time"])
                explored.append(res["explored_nodes_count"])
                lengths.append(res["path_length"])
                all_found = all_found and res["found_solution"]
            results[name] = {
                "found_solution": all_found,
                "iterations": iterations,
                "avg_search_time": _mean(times),
                "min_search_time": min(times),
                "max_search_time": max(times),
                "avg_explored_nodes": _mean(explored),
                "avg_path_length": _mean(lengths),
                "path_length": int(round(_mean(lengths))),
            }

        time_comparison = {a: results[a]["avg_search_time"] for a in names}
        explored_comparison = {a: results[a]["avg_explored_nodes"] for a in names}
        found = [a for a in names if results[a]["found_solution"]]
        path_length_comparison = {a: results[a]["avg_path_length"] for a in found}

        recommendations = self._build_recommendations(results, names)
        report = self._build_report(results, names, iterations)
        return {
            "success": True,
            "error": None,
            "iterations": iterations,
            "results": results,
            "time_comparison": time_comparison,
            "time_ranking": sorted(names, key=lambda a: time_comparison[a]),
            "explored_comparison": explored_comparison,
            "explored_ranking": sorted(names, key=lambda a: explored_comparison[a]),
            "path_length_comparison": path_length_comparison,
            "path_length_ranking": sorted(found, key=lambda a: path_length_comparison[a]),
            "recommendations": recommendations,
            "report": report,
        }

    @staticmethod
    def _build_recommendations(results, names):
        recs = []
        found = [a for a in names if results[a]["found_solution"]]
        if not found:
            recs.append("No algorithm found a path between the given start and end points; "
                        "verify the maze connectivity.")
            return recs

        fastest = min(found, key=lambda a: results[a]["avg_search_time"])
        recs.append(f"Fastest algorithm: {fastest.upper()} "
                    f"(avg {results[fastest]['avg_search_time'] * 1000:.3f} ms)")
        fewest = min(found, key=lambda a: results[a]["avg_explored_nodes"])
        recs.append(f"Fewest explored nodes: {fewest.upper()} "
                    f"(avg {results[fewest]['avg_explored_nodes']:.1f})")

        shortest = min(results[a]["avg_path_length"] for a in found)
        optimal = [a for a in found if results[a]["avg_path_length"] == shortest]
        recs.append(f"Shortest path length: {shortest:.0f} steps, achieved by "
                    f"{', '.join(a.upper() for a in optimal)}")

        if "dfs" in found and "bfs" in found and shortest > 0:
            dfs_len = results["dfs"]["avg_path_length"]
            bfs_len = results["bfs"]["avg_path_length"]
            if dfs_len > bfs_len:
                pct = (dfs_len - bfs_len) / bfs_len * 100
                recs.append(f"DFS path is {pct:.1f}% longer than the shortest path; "
                            "use BFS or A* when optimality matters.")

        if "astar" in found and "bfs" in found and results["bfs"]["avg_explored_nodes"] > 0:
            ratio = results["astar"]["avg_explored_nodes"] / results["bfs"]["avg_explored_nodes"]
            if ratio <= 0.8:
                recs.append(f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; "
                            "the heuristic pruning is effective on this maze.")
            else:
                recs.append(f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; "
                            "the maze is small or open, so the heuristic gains little.")

        if "astar" in found:
            best = "astar"
        elif "bfs" in found:
            best = "bfs"
        else:
            best = "dfs"
        recs.append(f"Recommended algorithm: {best.upper()} "
                    "(A* for complex or large mazes, BFS for multi-path shortest paths, "
                    "DFS for single-path mazes with low memory use).")
        return recs

    @staticmethod
    def _build_report(results, names, iterations):
        lines = [f"Algorithm performance comparison ({iterations} iteration(s))",
                 f"{'Algorithm':<10}{'Found':<8}{'Avg time (ms)':<16}{'Avg explored':<16}{'Avg path len':<14}"]
        for name in names:
            r = results[name]
            lines.append(f"{name.upper():<10}{str(r['found_solution']):<8}"
                         f"{r['avg_search_time'] * 1000:<16.4f}{r['avg_explored_nodes']:<16.1f}"
                         f"{r['avg_path_length']:<14.1f}")
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: Optional start; defaults to the first open cell (row-major).
            end_point: Optional end; defaults to the reachable cell farthest from start.

        Returns:
            dict with success, error, complexity_score (0-100), difficulty,
            path_length, branch_points, dead_ends, open_cells, start_point,
            end_point and the ratios used for scoring.
        """
        failure = {"success": False, "complexity_score": None, "difficulty": None,
                   "path_length": None, "branch_points": None, "dead_ends": None}
        try:
            maze = normalize_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return dict(failure, error=str(exc))
        if not np.any(maze == PATH):
            return dict(failure, error="maze contains no open cells")

        try:
            if start_point is None:
                row, col = np.argwhere(maze == PATH)[0]
                start = (int(row), int(col))
            else:
                start = validate_open_point(maze, start_point, "start_point")
            dist = bfs_distances(maze, start)
            if end_point is None:
                end = max(dist, key=dist.get)
            else:
                end = validate_open_point(maze, end_point, "end_point")
                if end not in dist:
                    return dict(failure, error=f"end point {list(end)} is not reachable from start")
        except (TypeError, ValueError) as exc:
            return dict(failure, error=str(exc))

        path_length = dist[end]
        grid = maze.tolist()
        branch_points = 0
        dead_ends = 0
        for cell in dist:
            degree = len(get_open_neighbors(grid, cell))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        open_count = len(dist)
        path_ratio = path_length / open_count
        branch_ratio = branch_points / open_count
        dead_ratio = dead_ends / open_count
        path_term = min(1.0, path_ratio * COMPLEXITY_SCALE["path"])
        branch_term = min(1.0, branch_ratio * COMPLEXITY_SCALE["branch"])
        dead_term = min(1.0, dead_ratio * COMPLEXITY_SCALE["dead_end"])
        score = 100.0 * (COMPLEXITY_WEIGHTS["path"] * path_term
                         + COMPLEXITY_WEIGHTS["branch"] * branch_term
                         + COMPLEXITY_WEIGHTS["dead_end"] * dead_term)
        score = round(score, 2)

        difficulty = DIFFICULTY_EXPERT
        for bound, label in DIFFICULTY_LEVELS:
            if score < bound:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_count,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "path_ratio": round(path_ratio, 4),
            "branch_ratio": round(branch_ratio, 4),
            "dead_end_ratio": round(dead_ratio, 4),
        }
