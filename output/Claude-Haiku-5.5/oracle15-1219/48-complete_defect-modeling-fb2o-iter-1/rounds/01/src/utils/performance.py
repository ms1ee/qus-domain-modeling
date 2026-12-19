"""Algorithm performance comparison and recommendation reporting."""

import numpy as np

from algorithms.search_common import validate_maze_array
from config import (
    DEFAULT_ITERATIONS,
    MAX_ITERATIONS,
    SUPPORTED_SOLVERS,
)
from maze_validator import MazeValidator
from path_finder import PathFinder


def _stats(values):
    arr = np.asarray(values, dtype=float)
    return {
        "mean": float(arr.mean()),
        "min": float(arr.min()),
        "max": float(arr.max()),
        "std": float(arr.std()),
        "runs": int(arr.size),
    }


class PerformanceAnalyzer:
    """Run and compare pathfinding algorithms on the same maze.

    Attributes:
        iterations: number of repetitions used in the last comparison.
    """

    def __init__(self, path_finder=None):
        self.iterations = DEFAULT_ITERATIONS
        self.path_finder = path_finder or PathFinder()
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Compare algorithms on one maze.

        Args:
            maze_matrix: numpy.ndarray of 0/1 values.
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.
            algorithms: list of "dfs", "bfs" and/or "astar".
            iterations: positive number of timed runs per algorithm.

        Returns:
            dict with success, time_statistics, nodes_explored_comparison,
            path_length_comparison, fastest_algorithm, recommendations (list[str])
            and report_text. On failure success is False with an ``error`` message.
        """
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            return self._error("algorithms must be a non-empty list of algorithm names")
        names = []
        for algo in algorithms:
            if not isinstance(algo, str) or algo.strip().lower() not in SUPPORTED_SOLVERS:
                return self._error(
                    f"Unsupported algorithm {algo!r}; choose from {SUPPORTED_SOLVERS}"
                )
            normalized = algo.strip().lower()
            if normalized not in names:
                names.append(normalized)

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            return self._error("iterations must be an integer")
        iterations = int(iterations)
        if iterations < 1 or iterations > MAX_ITERATIONS:
            return self._error(f"iterations must be between 1 and {MAX_ITERATIONS}")

        check = self._validator.validate(maze_matrix, start_point, end_point)
        if not check["valid"]:
            return self._error("Invalid maze input: " + "; ".join(check["errors"]))
        try:
            maze = validate_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        self.iterations = iterations
        time_stats = {}
        explored_cmp = {}
        length_cmp = {}
        for name in names:
            times, explored = [], []
            last = None
            for _ in range(iterations):
                result = self.path_finder.solve(name, maze, start_point, end_point)
                if not result["success"]:
                    return self._error(result.get("error", f"{name} failed"))
                times.append(result["search_time"])
                explored.append(result["explored_nodes_count"])
                last = result
            time_stats[name] = _stats(times)
            explored_cmp[name] = {
                "mean": float(np.mean(explored)),
                "min": int(np.min(explored)),
                "max": int(np.max(explored)),
                "last": int(last["explored_nodes_count"]),
            }
            length_cmp[name] = {
                "path_length": int(last["path_length"]),
                "found_solution": bool(last["found_solution"]),
            }

        recommendations = self._recommend(names, time_stats, explored_cmp, length_cmp)
        fastest = min(names, key=lambda n: time_stats[n]["mean"])
        report_text = self._format_report(
            names, iterations, time_stats, explored_cmp, length_cmp, recommendations
        )
        return {
            "success": True,
            "algorithms": names,
            "iterations": iterations,
            "time_statistics": time_stats,
            "nodes_explored_comparison": explored_cmp,
            "path_length_comparison": length_cmp,
            "fastest_algorithm": fastest,
            "recommendations": recommendations,
            "report_text": report_text,
        }

    @staticmethod
    def _recommend(names, time_stats, explored_cmp, length_cmp):
        recs = []
        if len(names) == 1:
            recs.append("Only one algorithm was compared; add more algorithms for a meaningful comparison.")
        fastest = min(names, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"Fastest average search time: {fastest} ({time_stats[fastest]['mean']:.6f} s)."
        )
        fewest = min(names, key=lambda n: explored_cmp[n]["mean"])
        recs.append(
            f"Fewest nodes explored on average: {fewest} ({explored_cmp[fewest]['mean']:.1f} nodes)."
        )

        found = [n for n in names if length_cmp[n]["found_solution"]]
        if not found:
            recs.append("No algorithm found a path between start and end; check connectivity.")
            return recs

        shortest = min(length_cmp[n]["path_length"] for n in found)
        optimal = [n for n in found if length_cmp[n]["path_length"] == shortest]
        recs.append(f"Shortest path length: {shortest} cells (found by: {', '.join(optimal)}).")
        for name in found:
            extra = length_cmp[name]["path_length"] - shortest
            if extra > 0:
                recs.append(
                    f"{name} path is {extra} cells longer than the optimal path; "
                    "prefer bfs or astar when the shortest path matters."
                )
        if "astar" in names and "bfs" in names:
            bfs_nodes = explored_cmp["bfs"]["mean"]
            astar_nodes = explored_cmp["astar"]["mean"]
            if bfs_nodes > 0:
                reduction = 100.0 * (1.0 - astar_nodes / bfs_nodes)
                if reduction > 0:
                    recs.append(
                        f"A* explored {reduction:.1f}% fewer nodes than BFS; "
                        "recommended for large or complex mazes."
                    )
                else:
                    recs.append(
                        "A* did not reduce explored nodes versus BFS on this maze; "
                        "BFS is an adequate choice for small mazes."
                    )
        if "dfs" in names and len(found) > 1 and "dfs" in optimal and len(optimal) == len(found):
            recs.append("DFS happened to find an optimal path here, but it is not guaranteed in general.")
        if "dfs" in names and "dfs" not in optimal and "dfs" in found:
            recs.append("DFS is memory-efficient for single-path searches but does not guarantee shortest paths.")
        return recs

    @staticmethod
    def _format_report(names, iterations, time_stats, explored_cmp, length_cmp, recommendations):
        lines = ["Algorithm performance comparison", f"Iterations per algorithm: {iterations}", ""]
        lines.append("Time statistics (s):")
        for name in names:
            t = time_stats[name]
            lines.append(
                f"  {name:<6} mean={t['mean']:.6f} min={t['min']:.6f} "
                f"max={t['max']:.6f} std={t['std']:.6f}"
            )
        lines.append("")
        lines.append("Nodes explored (mean):")
        for name in names:
            lines.append(f"  {name:<6} {explored_cmp[name]['mean']:.1f}")
        lines.append("")
        lines.append("Path length (cells):")
        for name in names:
            info = length_cmp[name]
            status = "found" if info["found_solution"] else "not found"
            lines.append(f"  {name:<6} {info['path_length']} ({status})")
        lines.append("")
        lines.append("Recommendations:")
        for rec in recommendations:
            lines.append(f"  - {rec}")
        return "\n".join(lines)

    @staticmethod
    def _error(message):
        return {"success": False, "error": message}
