"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from algorithms.grid_utils import check_maze_matrix, open_neighbors, prepare_search
from config import SUPPORTED_SOLVERS, normalize_algorithm_name
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": {
        "time": "O(V + E)",
        "space": "O(V) worst case (stack and parent map); often lowest memory",
        "optimal_path": False,
    },
    "bfs": {
        "time": "O(V + E)",
        "space": "O(V) (queue and parent map)",
        "optimal_path": True,
    },
    "astar": {
        "time": "O(E log V) with a Manhattan heuristic",
        "space": "O(V) (open heap, g-scores and parent map)",
        "optimal_path": True,
    },
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self.path_finder = path_finder or PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=("dfs", "bfs", "astar"), iterations=5):
        """Benchmark several algorithms on one maze.

        Args:
            maze_matrix: uint8 maze matrix.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: iterable of "dfs", "bfs", "astar".
            iterations: number of timed repetitions per algorithm (>= 1).

        Returns:
            dict with keys: success, error, start_point, end_point, iterations,
            algorithms, results (per algorithm statistics), comparison,
            time_ranking, recommendations (list[str]), report (str).
        """
        try:
            check_maze_matrix(maze_matrix)
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                    or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            if isinstance(algorithms, str) or not algorithms:
                raise ValueError("algorithms must be a non-empty list of algorithm names")
            names = []
            for algorithm in algorithms:
                name = normalize_algorithm_name(algorithm, SUPPORTED_SOLVERS)
                if name not in names:
                    names.append(name)
            start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error_report(str(exc))

        iterations = int(iterations)
        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(iterations):
                last = self.path_finder.solve(name, maze_matrix, start, end)
                if last["error"]:
                    return self._error_report(last["error"])
                times.append(last["search_time"])

            peak = self._peak_memory(name, maze_matrix, start, end)
            results[name] = {
                "found_solution": last["found_solution"],
                "path_length": last["path_length"],
                "explored_nodes_count": last["explored_nodes_count"],
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "peak_memory_bytes": int(peak),
                "space_complexity": SPACE_COMPLEXITY[name],
            }

        found = {n: r for n, r in results.items() if r["found_solution"]}
        optimal = min(r["path_length"] for r in found.values()) if found else None
        comparison = {
            "optimal_path_length": optimal,
            "fastest": min(names, key=lambda n: results[n]["avg_search_time"]),
            "fewest_explored": min(names, key=lambda n: results[n]["explored_nodes_count"]),
            "lowest_memory": min(names, key=lambda n: results[n]["peak_memory_bytes"]),
            "shortest_path": (min(found, key=lambda n: results[n]["path_length"])
                              if found else None),
        }
        time_ranking = sorted(names, key=lambda n: results[n]["avg_search_time"])
        recommendations = self._build_recommendations(results, names, optimal)
        report = self.format_report(names, results, start, end, iterations)

        return {
            "success": True,
            "error": None,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "iterations": iterations,
            "algorithms": names,
            "results": results,
            "comparison": comparison,
            "time_ranking": time_ranking,
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        Complexity score = path_length + 0.5 * (branch_points + dead_ends) + 0.05 * open_cells.
        Path length is the BFS shortest path (number of cells) between start and end.
        Defaults: start = [0, 0] (or first open cell), end = bottom-right (or last open cell).

        Returns:
            dict with keys: success, error, complexity_score, path_length,
            branch_points, dead_ends, open_cells, difficulty, shape.
        """
        try:
            check_maze_matrix(maze_matrix)
            maze = maze_matrix
            height, width = maze.shape
            open_cells = np.argwhere(maze == 0)
            if open_cells.size == 0:
                raise ValueError("maze has no open cells")
            if start_point is None:
                start_point = (0, 0) if maze[0, 0] == 0 else tuple(int(v) for v in open_cells[0])
            if end_point is None:
                end_point = ((height - 1, width - 1) if maze[height - 1, width - 1] == 0
                             else tuple(int(v) for v in open_cells[-1]))
            start, end = prepare_search(maze, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return {
                "success": False, "error": str(exc), "complexity_score": None,
                "path_length": None, "branch_points": None, "dead_ends": None,
                "open_cells": None, "difficulty": None, "shape": None,
            }

        bfs = self.path_finder.solve("bfs", maze, start, end)
        path_length = bfs["path_length"] if bfs["found_solution"] else 0

        branch_points = 0
        dead_ends = 0
        for row, col in open_cells:
            degree = len(open_neighbors(maze, (int(row), int(col))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        count = int(open_cells.shape[0])
        score = path_length + 0.5 * (branch_points + dead_ends) + 0.05 * count
        return {
            "success": True,
            "error": None,
            "complexity_score": round(float(score), 2),
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "open_cells": count,
            "difficulty": self._difficulty(score),
            "shape": (height, width),
        }

    @staticmethod
    def format_report(names, results, start, end, iterations):
        """Create a plain-text performance comparison table."""
        lines = [
            "Algorithm performance comparison",
            f"start={list(start)} end={list(end)} iterations={iterations}",
            f"{'algorithm':<10}{'avg_time(ms)':>14}{'explored':>12}"
            f"{'path_length':>13}{'peak_mem(KB)':>14}{'found':>8}",
        ]
        for name in names:
            r = results[name]
            lines.append(
                f"{name:<10}{r['avg_search_time'] * 1000:>14.3f}"
                f"{r['explored_nodes_count']:>12}{r['path_length']:>13}"
                f"{r['peak_memory_bytes'] / 1024:>14.1f}{str(r['found_solution']):>8}"
            )
        return "\n".join(lines)

    @staticmethod
    def _difficulty(score):
        if score < 20:
            return "easy"
        if score < 50:
            return "medium"
        if score < 100:
            return "hard"
        return "expert"

    @staticmethod
    def _peak_memory(name, maze, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        try:
            PathFinder().solve(name, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return peak

    @staticmethod
    def _build_recommendations(results, names, optimal):
        recs = []
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            recs.append("No algorithm found a path; verify the maze is connected and that "
                        "start and end are open cells.")
            return recs

        recs.append(f"The shortest path on this maze has {optimal} cells.")
        fastest = min(names, key=lambda n: results[n]["avg_search_time"])
        recs.append(f"Fastest on this maze: {fastest} "
                    f"(avg {results[fastest]['avg_search_time'] * 1000:.3f} ms).")

        if "bfs" in results:
            bfs = results["bfs"]
            if bfs["found_solution"] and bfs["path_length"] == optimal:
                recs.append("BFS guarantees the shortest path; use it when optimality matters "
                            "in multi-path mazes.")
        if "astar" in results:
            astar = results["astar"]
            if astar["found_solution"] and astar["path_length"] == optimal:
                recs.append("A* also finds an optimal path; it is the best choice for large or "
                            "complex mazes when optimality is required.")
            if "bfs" in results and results["bfs"]["explored_nodes_count"] > 0:
                ratio = astar["explored_nodes_count"] / results["bfs"]["explored_nodes_count"]
                if ratio <= 0.8:
                    recs.append(f"A* explored {ratio * 100:.0f}% of the nodes BFS explored; "
                                "prefer A* for large or complex mazes.")
                else:
                    recs.append(f"A* explored {ratio * 100:.0f}% of BFS's nodes here; the "
                                "heuristic gives little pruning on this small or open maze, "
                                "so BFS is equally suitable.")
        if "dfs" in results:
            dfs = results["dfs"]
            if dfs["found_solution"] and optimal and dfs["path_length"] > optimal:
                extra = (dfs["path_length"] - optimal) / optimal * 100
                recs.append(f"DFS found a path {extra:.0f}% longer than optimal; use DFS only "
                            "when any valid path suffices and memory is tight.")
            elif dfs["found_solution"]:
                recs.append("DFS happened to find an optimal path here, but it does not "
                            "guarantee one in general.")
        return recs

    @staticmethod
    def _error_report(message):
        return {
            "success": False,
            "error": message,
            "start_point": None,
            "end_point": None,
            "iterations": 0,
            "algorithms": [],
            "results": {},
            "comparison": {},
            "time_ranking": [],
            "recommendations": [],
            "report": "",
        }
