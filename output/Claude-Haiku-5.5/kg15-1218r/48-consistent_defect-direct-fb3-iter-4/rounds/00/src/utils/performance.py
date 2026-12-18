"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import statistics
import tracemalloc

import numpy as np

from algorithms.common import bfs_distances, normalize_point, prepare_search, require_int, validate_maze_matrix
from config import DEFAULT_ITERATIONS, DIFFICULTY_THRESHOLDS, PATH_VALUE
from path_finder import PathFinder

THEORETICAL_SPACE = {
    "dfs": "O(V) worst case for stack and visited map; O(depth) typical",
    "bfs": "O(V) for queue, parent map and visited set",
    "astar": "O(V) for open heap, g-score map, parent map and closed set",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms, iterations=DEFAULT_ITERATIONS):
        """Run and compare several pathfinding algorithms on one maze.

        Args:
            maze_matrix: 2-D 0/1 maze (0 = path, 1 = wall).
            start_point, end_point: [row, col] coordinates.
            algorithms: list of algorithm names, e.g. ["dfs", "bfs", "astar"].
            iterations: number of timed repetitions per algorithm.

        Returns:
            dict with keys: success, error, algorithms, iterations,
            time_performance, explored_nodes, path_length, found_solution,
            space_complexity, fastest_algorithm, recommendations (list[str]), report (str).
        """
        result = {
            "success": False,
            "error": None,
            "algorithms": [],
            "iterations": 0,
            "time_performance": {},
            "explored_nodes": {},
            "path_length": {},
            "found_solution": {},
            "space_complexity": {},
            "fastest_algorithm": None,
            "recommendations": [],
            "report": "",
        }
        try:
            runs = require_int(iterations, "iterations")
            if runs < 1:
                raise ValueError("iterations must be at least 1")
            if isinstance(algorithms, str) or not algorithms:
                raise ValueError("algorithms must be a non-empty list of algorithm names")
            names = []
            for algorithm in algorithms:
                name = PathFinder.normalize_algorithm(algorithm)
                if name not in names:
                    names.append(name)

            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
            stats = {}
            for name in names:
                times = []
                last = None
                for _ in range(runs):
                    outcome = self._finder.solve(name, maze, start, end)
                    if not outcome["success"]:
                        raise ValueError(f"{name} failed: {outcome['error']}")
                    times.append(outcome["search_time"] * 1000.0)
                    last = outcome
                peak_kb = self._measure_peak_memory(name, maze, start, end)
                stats[name] = {
                    "found_solution": last["found_solution"],
                    "path_length": last["path_length"],
                    "explored": last["explored_nodes_count"],
                    "mean_ms": statistics.mean(times),
                    "min_ms": min(times),
                    "max_ms": max(times),
                    "std_ms": statistics.pstdev(times),
                    "peak_kb": peak_kb,
                }

            for name, item in stats.items():
                result["time_performance"][name] = {
                    "mean_ms": item["mean_ms"],
                    "min_ms": item["min_ms"],
                    "max_ms": item["max_ms"],
                    "std_ms": item["std_ms"],
                }
                result["explored_nodes"][name] = item["explored"]
                result["path_length"][name] = item["path_length"]
                result["found_solution"][name] = item["found_solution"]
                result["space_complexity"][name] = {
                    "theoretical": THEORETICAL_SPACE[name],
                    "peak_memory_kb": item["peak_kb"],
                }

            found = [n for n in names if stats[n]["found_solution"]]
            if found:
                result["fastest_algorithm"] = min(found, key=lambda n: stats[n]["mean_ms"])
            result["algorithms"] = names
            result["iterations"] = runs
            result["recommendations"] = self._build_recommendations(stats, names)
            result["report"] = self._format_report(result)
            result["success"] = True
        except Exception as exc:  # noqa: BLE001
            result["error"] = str(exc)
        return result

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        Path length counts only cells on the shortest start-end path; branch
        points and dead ends are reported separately and are not part of it.
        complexity_score = 100 * path_length / open_cells, so that a maze in which
        the solution covers a larger share of the passages scores higher.
        Start defaults to the first open cell; end defaults to the cell farthest
        from start.

        Returns:
            dict with keys: success, error, complexity_score, difficulty_level,
            statistics (path_length, branch_points, dead_ends, open_cells,
            total_cells, shape, start_point, end_point).
        """
        result = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty_level": None,
            "statistics": {},
        }
        try:
            maze = validate_maze_matrix(maze_matrix)
            open_positions = np.argwhere(maze == PATH_VALUE)
            if len(open_positions) == 0:
                raise ValueError("maze has no open path cells")

            if start_point is None:
                start = (int(open_positions[0][0]), int(open_positions[0][1]))
            else:
                start = normalize_point(start_point, "start_point")
                self._check_open(maze, start, "start_point")

            dist, order = bfs_distances(maze, start)
            if end_point is None:
                end = order[-1]
            else:
                end = normalize_point(end_point, "end_point")
                self._check_open(maze, end, "end_point")
            if dist[end] < 0:
                raise ValueError("end point is not reachable from start point")

            path_length = int(dist[end]) + 1
            open_mask = maze == PATH_VALUE
            padded = np.pad(open_mask.astype(np.int32), 1)
            degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                      + padded[1:-1, :-2] + padded[1:-1, 2:])
            branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
            dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

            open_cells = int(len(open_positions))
            score = round(min(100.0, 100.0 * path_length / open_cells), 2)
            difficulty = DIFFICULTY_THRESHOLDS[-1][1]
            for threshold, label in DIFFICULTY_THRESHOLDS:
                if score >= threshold:
                    difficulty = label
                    break

            result.update(
                success=True,
                complexity_score=score,
                difficulty_level=difficulty,
                statistics={
                    "path_length": path_length,
                    "branch_points": branch_points,
                    "dead_ends": dead_ends,
                    "open_cells": open_cells,
                    "total_cells": int(maze.size),
                    "shape": [int(maze.shape[0]), int(maze.shape[1])],
                    "start_point": [int(start[0]), int(start[1])],
                    "end_point": [int(end[0]), int(end[1])],
                },
            )
        except Exception as exc:  # noqa: BLE001
            result["error"] = str(exc)
        return result

    # ----------------------------------------------------------------- helpers

    @staticmethod
    def _check_open(maze, point, name):
        from algorithms.common import check_point_in_bounds

        check_point_in_bounds(maze.shape, point, name)
        if maze[point] != PATH_VALUE:
            raise ValueError(f"{name} {list(point)} is a wall")

    def _measure_peak_memory(self, name, maze, start, end):
        """Return the peak traced memory (KB) during one solve."""
        started = not tracemalloc.is_tracing()
        if started:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()
        try:
            self._finder.solve(name, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if started:
                tracemalloc.stop()
        return peak / 1024.0

    @staticmethod
    def _build_recommendations(stats, names):
        recommendations = []
        found = [n for n in names if stats[n]["found_solution"]]
        if not found:
            return ["No algorithm found a path between start and end; "
                    "check the maze connectivity with MazeValidator."]
        missing = [n for n in names if n not in found]
        if missing:
            recommendations.append(f"Algorithms {', '.join(missing)} did not find a solution.")

        shortest = min(stats[n]["path_length"] for n in found)
        optimal = [n for n in found if stats[n]["path_length"] == shortest]
        recommendations.append(
            f"Shortest path length is {shortest} cells; optimal on this maze: {', '.join(optimal)}."
        )
        if "dfs" in found and stats["dfs"]["path_length"] > shortest:
            recommendations.append(
                f"DFS found a longer path ({stats['dfs']['path_length']} vs {shortest}); "
                "use BFS or A* when the shortest path matters. DFS suits single-path "
                "scenarios with low memory usage."
            )
        if "bfs" in found:
            recommendations.append(
                "BFS guarantees the shortest path and is suitable for multi-path mazes."
            )
        if "bfs" in found and "astar" in found and stats["bfs"]["explored"] > 0:
            ratio = stats["astar"]["explored"] / stats["bfs"]["explored"]
            if ratio <= 0.8:
                recommendations.append(
                    f"A* explored {ratio:.0%} of the nodes explored by BFS while keeping "
                    "the optimal path length; prefer A* for larger or complex mazes."
                )
            else:
                recommendations.append(
                    f"A* explored {ratio:.0%} of the nodes explored by BFS on this maze, "
                    "so the heuristic gives little benefit here; A* is best suited to "
                    "small, simple mazes."
                )
        fastest = min(found, key=lambda n: stats[n]["mean_ms"])
        recommendations.append(
            f"Fastest measured algorithm: {fastest} ({stats[fastest]['mean_ms']:.3f} ms mean)."
        )
        lowest_memory = min(found, key=lambda n: stats[n]["peak_kb"])
        recommendations.append(
            f"Lowest peak memory: {lowest_memory} ({stats[lowest_memory]['peak_kb']:.1f} KB)."
        )
        return recommendations

    @staticmethod
    def _format_report(result):
        lines = ["Algorithm performance comparison", "=" * 34]
        lines.append(f"{'algorithm':<10}{'mean ms':>12}{'explored':>12}{'path len':>12}{'peak KB':>12}")
        for name in result["algorithms"]:
            time_item = result["time_performance"][name]
            lines.append(
                f"{name:<10}{time_item['mean_ms']:>12.4f}"
                f"{result['explored_nodes'][name]:>12}"
                f"{result['path_length'][name]:>12}"
                f"{result['space_complexity'][name]['peak_memory_kb']:>12.1f}"
            )
        lines.append("")
        lines.append("Recommendations:")
        for item in result["recommendations"]:
            lines.append(f"- {item}")
        return "\n".join(lines)
