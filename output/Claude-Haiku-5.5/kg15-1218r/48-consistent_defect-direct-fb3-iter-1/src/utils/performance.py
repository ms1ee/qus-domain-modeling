"""Performance comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from algorithms.common import as_maze_array, bfs_distances, farthest_point, iter_neighbors, normalize_point
from config import (
    DEFAULT_ITERATIONS,
    DIFFICULTY_LEVELS,
    MAX_ITERATIONS,
    PATH_VALUE,
    SUPPORTED_SOLVERS,
)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    SPACE_COMPLEXITY = {
        "dfs": "Time O(V+E); space O(V) for visited set and backtracking stack",
        "bfs": "Time O(V+E); space O(V) for the queue and parent map",
        "astar": "Time O(E log V); space O(V) for open set, g-scores and parent map",
    }

    def __init__(self, path_finder=None):
        self.path_finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: maze (0 = path, 1 = wall).
            start_point / end_point: [row, col] coordinates.
            algorithms: list of "dfs", "bfs", "astar" (default: all).
            iterations: number of timed runs per algorithm.

        Returns:
            dict with keys: success, time_statistics, explored_nodes,
            path_lengths, found_solution, peak_memory_bytes,
            space_complexity, report (str), recommendations (list[str]),
            errors (dict). On invalid input success is False with an error key.
        """
        try:
            maze = as_maze_array(maze_matrix)
            start = normalize_point(start_point, maze.shape, "start_point")
            end = normalize_point(end_point, maze.shape, "end_point")
            names = self._normalize_algorithms(algorithms)
            runs = self._normalize_iterations(iterations)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "recommendations": []}

        times, explored, lengths, found, memory, errors = {}, {}, {}, {}, {}, {}
        for name in names:
            samples = []
            last = None
            for _ in range(runs):
                result = self.path_finder.solve(name, maze, start, end)
                if not result.get("success"):
                    errors[name] = result.get("error")
                    break
                samples.append(float(result["search_time"]))
                last = result
            if last is None:
                continue
            arr = np.asarray(samples, dtype=float)
            times[name] = {
                "mean": float(arr.mean()),
                "min": float(arr.min()),
                "max": float(arr.max()),
                "std": float(arr.std()),
                "runs": len(samples),
            }
            explored[name] = int(last["explored_nodes_count"])
            lengths[name] = int(last["path_length"])
            found[name] = bool(last["found_solution"])
            memory[name] = self._peak_memory(name, maze, start, end)

        solved = [n for n in names if n in times]
        recommendations = self._build_recommendations(solved, times, explored, lengths, found, memory)
        report = self._build_report(solved, times, explored, lengths, found, memory, recommendations)
        return {
            "success": True,
            "error": None,
            "maze_shape": [int(maze.shape[0]), int(maze.shape[1])],
            "iterations": runs,
            "time_statistics": times,
            "explored_nodes": explored,
            "path_lengths": lengths,
            "found_solution": found,
            "peak_memory_bytes": memory,
            "space_complexity": {n: self.SPACE_COMPLEXITY[n] for n in solved},
            "report": report,
            "recommendations": recommendations,
            "errors": errors,
        }

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the complexity of a maze.

        The start is the first open cell in row-major order and the end is the
        open cell farthest from it. The complexity score is the percentage of
        open cells lying on that solution path (higher = more of the maze must
        be traversed). Branch points (3+ open neighbours) and dead ends
        (exactly 1 open neighbour) are reported as statistics only.

        Returns:
            dict with keys: success, complexity_score, difficulty_level,
            statistics (path_length, branch_points, dead_ends, open_cells,
            maze_shape), error.
        """
        try:
            maze = as_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc)}

        open_cells = np.argwhere(maze == PATH_VALUE)
        if open_cells.size == 0:
            return {"success": False, "error": "maze contains no path cells"}

        start = (int(open_cells[0][0]), int(open_cells[0][1]))
        end = farthest_point(maze, start)
        dist = bfs_distances(maze, start)
        path_length = int(dist[end]) + 1  # number of cells on the path

        branch_points = 0
        dead_ends = 0
        for row, col in open_cells:
            degree = sum(1 for n in iter_neighbors(int(row), int(col), maze.shape)
                         if maze[n] == PATH_VALUE)
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        open_count = int(open_cells.shape[0])
        score = min(100.0, round(100.0 * path_length / open_count, 2))
        difficulty = "expert"
        for threshold, label in DIFFICULTY_LEVELS:
            if score < threshold:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty_level": difficulty,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "maze_shape": [int(maze.shape[0]), int(maze.shape[1])],
            },
        }

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            return list(SUPPORTED_SOLVERS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            raise TypeError("algorithms must be a list of algorithm names")
        names = []
        for item in algorithms:
            name = item.lower() if isinstance(item, str) else None
            if name not in SUPPORTED_SOLVERS:
                raise ValueError(f"unsupported algorithm {item!r}; choose from {list(SUPPORTED_SOLVERS)}")
            if name not in names:
                names.append(name)
        if not names:
            raise ValueError("at least one algorithm must be specified")
        return names

    @staticmethod
    def _normalize_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations < 1 or iterations > MAX_ITERATIONS:
            raise ValueError(f"iterations must be between 1 and {MAX_ITERATIONS}")
        return int(iterations)

    def _peak_memory(self, name, maze, start, end):
        started = not tracemalloc.is_tracing()
        if started:
            tracemalloc.start()
        try:
            base, _ = tracemalloc.get_traced_memory()
            tracemalloc.reset_peak()
            self.path_finder.solve(name, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
            return int(max(0, peak - base))
        finally:
            if started:
                tracemalloc.stop()

    @staticmethod
    def _build_recommendations(solved, times, explored, lengths, found, memory):
        recs = []
        solvers = [n for n in solved if found[n]]
        if not solved:
            return ["No algorithm was evaluated successfully."]
        if not solvers:
            return ["No algorithm found a path between the start and end points; "
                    "check reachability before choosing an algorithm."]

        shortest = min(lengths[n] for n in solvers)
        optimal = [n.upper() for n in solvers if lengths[n] == shortest]
        recs.append(f"Shortest path length is {shortest}; {', '.join(optimal)} returned an optimal path. "
                    "Use BFS or A* when the shortest path is required.")
        for n in solvers:
            if lengths[n] > shortest:
                recs.append(f"{n.upper()} returned a path of length {lengths[n]}, longer than the optimal "
                            f"{shortest}; accept it only when any single path is sufficient.")

        fastest = min(solvers, key=lambda n: times[n]["mean"])
        recs.append(f"Fastest mean search time: {fastest.upper()} "
                    f"({times[fastest]['mean']:.6f} s).")

        fewest = min(solvers, key=lambda n: explored[n])
        recs.append(f"{fewest.upper()} explored the fewest nodes ({explored[fewest]}); "
                    "prefer it for large or complex mazes.")

        if "astar" in solvers and "bfs" in solvers and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio < 0.8:
                recs.append(f"A* explored {ratio:.0%} of the nodes explored by BFS; "
                            "A* is recommended for larger or more complex mazes.")
            else:
                recs.append("A* gave little node reduction over BFS on this maze; "
                            "BFS is adequate for small, simple mazes.")

        if "dfs" in solvers:
            lowest = min(solvers, key=lambda n: memory.get(n, 0))
            if lowest == "dfs":
                recs.append("DFS used the least peak memory; it suits memory-constrained use "
                            "where any single path is acceptable.")
        return recs

    @staticmethod
    def _build_report(solved, times, explored, lengths, found, memory, recommendations):
        lines = ["Algorithm performance comparison", "=" * 40]
        header = f"{'algorithm':<10}{'mean(s)':>12}{'explored':>12}{'path_len':>10}{'found':>8}{'peak(B)':>12}"
        lines.append(header)
        for n in solved:
            lines.append(f"{n:<10}{times[n]['mean']:>12.6f}{explored[n]:>12d}"
                         f"{lengths[n]:>10d}{str(found[n]):>8}{memory.get(n, 0):>12d}")
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recommendations)
        return "\n".join(lines)
