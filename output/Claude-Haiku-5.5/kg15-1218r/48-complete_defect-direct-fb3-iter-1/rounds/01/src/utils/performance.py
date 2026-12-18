"""Performance comparison and complexity evaluation for maze algorithms."""

import numpy as np

from grid_utils import OPEN_VALUE, prepare_search, validate_maze_array
from path_finder import PathFinder

ALIASES = {"dfs": "dfs", "bfs": "bfs", "astar": "astar", "a*": "astar"}


def normalize_algorithm(name):
    """Return canonical algorithm name or None when unsupported."""
    if not isinstance(name, str):
        return None
    return ALIASES.get(name.strip().lower().replace(" ", ""))


class PerformanceAnalyzer:
    """Compare search algorithms and evaluate maze complexity."""

    def __init__(self, path_finder=None):
        self.path_finder = path_finder or PathFinder()

    @staticmethod
    def _failure(message):
        return {"success": False, "error": message, "results": {},
                "comparison": {}, "recommendations": [], "report": ""}

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Benchmark several algorithms on one maze.

        Returns:
            dict with success, error, results (per algorithm statistics),
            comparison (fastest / fewest explored / shortest path),
            recommendations (list[str]) and report (text).
        """
        if (isinstance(iterations, (bool, np.bool_))
                or not isinstance(iterations, (int, np.integer)) or iterations < 1):
            return self._failure("iterations must be a positive integer")
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            return self._failure("algorithms must be a non-empty list")
        names = []
        for algo in algorithms:
            norm = normalize_algorithm(algo)
            if norm is None:
                return self._failure(f"unsupported algorithm {algo!r}")
            if norm not in names:
                names.append(norm)
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        results = {}
        for name in names:
            times = []
            explored = path_len = found = None
            for _ in range(int(iterations)):
                res = self.path_finder.solve(name, maze, list(start), list(end))
                if res.get("error"):
                    return self._failure(res["error"])
                times.append(res["search_time"])
                explored = res["explored_nodes_count"]
                path_len = res["path_length"]
                found = res["found_solution"]
            results[name] = {
                "found_solution": bool(found),
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "explored_nodes": int(explored),
                "path_length": int(path_len),
                "iterations": int(iterations),
            }

        found_names = [n for n in names if results[n]["found_solution"]]
        comparison = {}
        if found_names:
            comparison["fastest"] = min(found_names, key=lambda n: results[n]["avg_search_time"])
            comparison["fewest_explored_nodes"] = min(
                found_names, key=lambda n: results[n]["explored_nodes"])
            comparison["shortest_path"] = min(found_names, key=lambda n: results[n]["path_length"])
            comparison["path_lengths_consistent"] = len(
                {results[n]["path_length"] for n in found_names}) == 1

        recommendations = self._build_recommendations(results, found_names)
        report = self._format_report(results, names, iterations, comparison, recommendations)
        return {
            "success": True,
            "error": None,
            "results": results,
            "comparison": comparison,
            "recommendations": recommendations,
            "report": report,
        }

    @staticmethod
    def _build_recommendations(results, found_names):
        if not found_names:
            return ["No algorithm found a path; verify that start and end are connected."]
        recs = []
        fastest = min(found_names, key=lambda n: results[n]["avg_search_time"])
        recs.append(f"Fastest on this maze: {fastest.upper()}.")
        lengths = {n: results[n]["path_length"] for n in found_names}
        shortest = min(lengths.values())
        if len(set(lengths.values())) > 1:
            recs.append("Path lengths differ between algorithms; prefer BFS or A* "
                        "when the shortest path is required.")
        if "dfs" in found_names and lengths["dfs"] > shortest:
            recs.append(f"DFS path is {lengths['dfs'] - shortest} cells longer than the "
                        "optimal path; use A* for optimal paths on complex mazes.")
        min_explored = min(results[n]["explored_nodes"] for n in found_names)
        for n in found_names:
            if n == "dfs" and results[n]["explored_nodes"] == min_explored:
                recs.append("DFS explored the fewest nodes; suitable for single-path "
                            "search with low memory usage.")
                break
        if "astar" in found_names and "bfs" in found_names:
            bfs_exp = results["bfs"]["explored_nodes"]
            astar_exp = results["astar"]["explored_nodes"]
            if bfs_exp > 0:
                ratio = astar_exp / bfs_exp * 100.0
                recs.append(f"A* explored {ratio:.1f}% of the nodes BFS explored; "
                            "recommended for large or complex mazes.")
        return recs

    @staticmethod
    def _format_report(results, names, iterations, comparison, recommendations):
        lines = ["Algorithm performance comparison",
                 f"Iterations per algorithm: {iterations}", ""]
        for name in names:
            r = results[name]
            lines.append(
                f"{name.upper():<6} avg_time={r['avg_search_time']:.6f}s "
                f"explored={r['explored_nodes']} path_length={r['path_length']} "
                f"found={r['found_solution']}")
        if comparison:
            lines.append("")
            for key, value in comparison.items():
                lines.append(f"{key}: {value}")
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recommendations)
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        If start/end are omitted, the first and last open cells are used.

        Returns:
            dict with success, complexity_score (0-100), difficulty,
            path_length, branch_points, dead_ends, open_cells, total_cells,
            solvable, statistics and error.
        """
        try:
            maze = validate_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc)}
        open_mask = maze == OPEN_VALUE
        open_cells = int(open_mask.sum())
        total_cells = int(maze.size)
        if open_cells == 0:
            return {"success": False, "error": "maze contains no open cells"}

        padded = np.pad(open_mask, 1, mode="constant", constant_values=False)
        neighbor_count = (padded[:-2, 1:-1].astype(np.int32) + padded[2:, 1:-1]
                          + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_points = int(np.count_nonzero(open_mask & (neighbor_count >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (neighbor_count == 1)))

        open_coords = np.argwhere(open_mask)
        first = [int(open_coords[0][0]), int(open_coords[0][1])]
        last = [int(open_coords[-1][0]), int(open_coords[-1][1])]
        start_arg = start_point if start_point is not None else first
        end_arg = end_point if end_point is not None else last

        solvable = False
        path_length = 0
        error = None
        res = self.path_finder.solve("bfs", maze, start_arg, end_arg)
        if res.get("error"):
            error = res["error"]
        else:
            solvable = res["found_solution"]
            path_length = res["path_length"]

        path_ratio = path_length / open_cells
        branch_density = branch_points / open_cells
        dead_density = dead_ends / open_cells
        score = 100.0 * (0.4 * min(1.0, path_ratio * 2.0)
                         + 0.3 * min(1.0, branch_density * 2.5)
                         + 0.3 * min(1.0, dead_density * 2.5))
        score = round(score, 2)
        if score < 25:
            difficulty = "easy"
        elif score < 50:
            difficulty = "medium"
        elif score < 75:
            difficulty = "hard"
        else:
            difficulty = "expert"

        return {
            "success": error is None,
            "error": error,
            "complexity_score": score,
            "difficulty": difficulty,
            "path_length": int(path_length),
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_cells,
            "total_cells": total_cells,
            "solvable": bool(solvable),
            "statistics": {
                "path_length": int(path_length),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_ratio": round(open_cells / total_cells, 4),
                "path_ratio": round(path_ratio, 4),
            },
        }
