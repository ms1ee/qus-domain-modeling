"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import numpy as np

from algorithms._common import default_endpoints
from config import PATH
from maze_validator import DIRECTIONS, bfs_distances, count_open_regions, parse_point, to_maze_array
from path_finder import PathFinder, normalize_algorithm

DIFFICULTY_THRESHOLDS = ((15.0, "Easy"), (40.0, "Medium"), (100.0, "Hard"))


def _farthest(dist):
    return max(dist, key=lambda node: dist[node])


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Benchmark several pathfinding algorithms on one maze.

        Args:
            maze_matrix: Maze matrix (0 path, 1 wall).
            start_point: [row, column] start (None selects a default).
            end_point: [row, column] end (None selects a default).
            algorithms: List such as ["dfs", "bfs", "astar"].
            iterations: Number of repeated timed runs per algorithm (>= 1).

        Returns:
            dict: success, error, start_point, end_point, iterations, algorithms,
            results (per algorithm statistics), time_comparison,
            explored_comparison, path_length_comparison, best_algorithm,
            recommendations (list[str]), report (str).
        """
        try:
            maze = to_maze_array(maze_matrix)
            names = self._normalize_algorithms(algorithms)
            repeats = self._check_iterations(iterations)
            start, end = self._resolve_endpoints(maze, start_point, end_point)
        except ValueError as exc:
            return self._comparison_error(str(exc))

        results = {name: self._benchmark(name, maze, start, end, repeats) for name in names}
        evaluated = [n for n in names if results[n]["success"]]
        best, recommendations = self._recommend(results, evaluated)
        report = self._format_report(names, results, start, end, repeats, recommendations)
        return {
            "success": True,
            "error": None,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "iterations": repeats,
            "algorithms": names,
            "results": results,
            "time_comparison": {n: results[n]["avg_time"] for n in evaluated},
            "explored_comparison": {n: results[n]["avg_explored_nodes"] for n in evaluated},
            "path_length_comparison": {n: results[n]["path_length"] for n in evaluated},
            "best_algorithm": best,
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix):
        """Compute structural statistics and a complexity score for a maze.

        Score = 0.1*open_cells + 0.5*branch_points + 0.5*dead_ends + 0.3*path_length,
        so larger and more intricate mazes score higher.

        Returns:
            dict: success, error, complexity_score, difficulty, path_length,
            branch_points, dead_ends, statistics.
        """
        try:
            maze = to_maze_array(maze_matrix)
        except ValueError as exc:
            return self._complexity_error(str(exc))

        rows, cols = maze.shape
        open_positions = np.argwhere(maze == PATH)
        open_cells = len(open_positions)
        if open_cells == 0:
            return self._complexity_error("maze contains no open cells")

        branch_points = 0
        dead_ends = 0
        for r, c in open_positions:
            r, c = int(r), int(c)
            degree = 0
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
                    degree += 1
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        first = (int(open_positions[0][0]), int(open_positions[0][1]))
        far_a = _farthest(bfs_distances(maze, first))
        dist_b = bfs_distances(maze, far_a)
        far_b = _farthest(dist_b)
        path_length = dist_b[far_b] + 1  # node count, consistent with PathFinder.path_length

        regions = count_open_regions(maze)
        score = round(0.1 * open_cells + 0.5 * branch_points + 0.5 * dead_ends + 0.3 * path_length, 2)
        difficulty = "Expert"
        for threshold, label in DIFFICULTY_THRESHOLDS:
            if score < threshold:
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
            "statistics": {
                "shape": [rows, cols],
                "open_cells": open_cells,
                "wall_cells": int(maze.size - open_cells),
                "open_ratio": round(open_cells / maze.size, 4),
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "connected": regions == 1,
                "open_regions": regions,
            },
        }

    # ----- helpers -----

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of 'dfs', 'bfs' or 'astar'")
        names = []
        for algorithm in algorithms:
            key = normalize_algorithm(algorithm)
            if key is None:
                raise ValueError(f"unknown pathfinding algorithm {algorithm!r}")
            if key not in names:
                names.append(key)
        return names

    @staticmethod
    def _check_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise ValueError(f"iterations must be an integer, got {iterations!r}")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    @staticmethod
    def _resolve_endpoints(maze, start_point, end_point):
        if start_point is None or end_point is None:
            default_start, default_end = default_endpoints(maze)
            start = default_start if start_point is None else parse_point(start_point, "start_point")
            end = default_end if end_point is None else parse_point(end_point, "end_point")
            return start, end
        return parse_point(start_point, "start_point"), parse_point(end_point, "end_point")

    def _benchmark(self, name, maze, start, end, repeats):
        times = []
        explored = []
        found_flags = []
        path_length = 0
        for run in range(repeats):
            result = self._finder.solve(name, maze, start, end)
            if result["error"] is not None:
                return self._algorithm_error(result["error"], repeats)
            times.append(result["search_time"])
            explored.append(result["explored_nodes_count"])
            found_flags.append(result["found_solution"])
            if run == 0:
                path_length = result["path_length"]
        return {
            "success": True,
            "error": None,
            "found_solution": all(found_flags),
            "iterations": repeats,
            "avg_time": sum(times) / len(times),
            "min_time": min(times),
            "max_time": max(times),
            "avg_explored_nodes": sum(explored) / len(explored),
            "path_length": path_length,
        }

    @staticmethod
    def _recommend(results, evaluated):
        if not evaluated:
            return None, ["No algorithm could be evaluated; check the maze and endpoints."]
        recommendations = []
        found = [n for n in evaluated if results[n]["found_solution"]]
        for name in evaluated:
            if not results[name]["found_solution"]:
                recommendations.append(f"{name} did not find a path between the endpoints.")
        if not found:
            recommendations.append(
                "No algorithm found a path; the maze may be disconnected or the endpoints may be blocked."
            )
            return None, recommendations

        optimal_length = min(results[n]["path_length"] for n in found)
        optimal = [n for n in found if results[n]["path_length"] == optimal_length]
        best = min(optimal, key=lambda n: (results[n]["avg_explored_nodes"], results[n]["avg_time"]))
        fastest = min(found, key=lambda n: results[n]["avg_time"])

        recommendations.append(
            f"Recommended algorithm: {best} (shortest path length {optimal_length}, "
            f"fewest explored nodes among optimal solvers)."
        )
        if fastest not in optimal:
            recommendations.append(
                f"{fastest} is the fastest but returns a path of length "
                f"{results[fastest]['path_length']} instead of {optimal_length}; use it when speed "
                f"matters more than path quality."
            )
        for name in found:
            if name not in optimal:
                gap = results[name]["path_length"] - optimal_length
                recommendations.append(f"{name} finds a path {gap} step(s) longer than the optimal one.")
        if "astar" in optimal and "bfs" in optimal:
            bfs_explored = results["bfs"]["avg_explored_nodes"]
            if bfs_explored > 0:
                ratio = results["astar"]["avg_explored_nodes"] / bfs_explored
                recommendations.append(f"A* explored {ratio:.0%} of the nodes explored by BFS.")
        return best, recommendations

    @staticmethod
    def _format_report(names, results, start, end, repeats, recommendations):
        lines = [
            f"Algorithm comparison (start={list(start)}, end={list(end)}, iterations={repeats})",
            f"{'algorithm':<12}{'found':<8}{'avg_time(s)':<14}{'explored':<12}{'path_len':<10}",
        ]
        for name in names:
            record = results[name]
            if not record["success"]:
                lines.append(f"{name:<12}error: {record['error']}")
                continue
            lines.append(
                f"{name:<12}{str(record['found_solution']):<8}{record['avg_time']:<14.6f}"
                f"{record['avg_explored_nodes']:<12.1f}{record['path_length']:<10}"
            )
        lines.append("Recommendations:")
        lines.extend(f"- {text}" for text in recommendations)
        return "\n".join(lines)

    @staticmethod
    def _algorithm_error(message, repeats):
        return {
            "success": False,
            "error": message,
            "found_solution": False,
            "iterations": repeats,
            "avg_time": 0.0,
            "min_time": 0.0,
            "max_time": 0.0,
            "avg_explored_nodes": 0.0,
            "path_length": 0,
        }

    @staticmethod
    def _comparison_error(message):
        return {
            "success": False,
            "error": message,
            "start_point": None,
            "end_point": None,
            "iterations": 0,
            "algorithms": [],
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "best_algorithm": None,
            "recommendations": [],
            "report": f"Comparison failed: {message}",
        }

    @staticmethod
    def _complexity_error(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "difficulty": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "statistics": {},
        }
