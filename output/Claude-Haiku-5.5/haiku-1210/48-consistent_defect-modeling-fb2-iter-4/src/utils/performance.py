"""Performance comparison of pathfinding algorithms and maze complexity."""

import tracemalloc
from collections import deque

import numpy as np

from algorithms.common import (
    DIRECTIONS,
    PATH_VALUE,
    open_neighbors,
    prepare_maze,
    to_point,
)
from config import DEFAULT_CONFIG
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case; stack holds one branch",
    "bfs": "O(V) worst case; queue holds one frontier",
    "astar": "O(V) worst case; open set plus g-score map",
}

TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V) with a Manhattan heuristic",
}


def _error(message):
    return {"success": False, "error": message}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self.algorithms = []
        self.iterations = 0

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None):
        """Benchmark the given algorithms on one maze.

        Returns:
            dict with keys success, error, time_statistics,
            explored_node_counts, path_lengths, found_solution,
            space_usage and recommendations (list[str]).
        """
        if iterations is None:
            iterations = DEFAULT_CONFIG["default_iterations"]
        try:
            maze = prepare_maze(maze_matrix)
            start = to_point(start_point, "start_point")
            end = to_point(end_point, "end_point")
        except (TypeError, ValueError) as exc:
            return _error(str(exc))

        if algorithms is None:
            algorithms = list(SUPPORTED_ALGORITHMS)
        elif isinstance(algorithms, str):
            algorithms = [algorithms]
        if not algorithms:
            return _error("algorithms must contain at least one algorithm")
        names = []
        for algorithm in algorithms:
            name = algorithm.lower() if isinstance(algorithm, str) else None
            if name not in SUPPORTED_ALGORITHMS:
                return _error(
                    f"unsupported algorithm '{algorithm}'; choose from {SUPPORTED_ALGORITHMS}"
                )
            names.append(name)
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                or iterations < 1:
            return _error("iterations must be a positive integer")

        self.algorithms = names
        self.iterations = int(iterations)
        finder = PathFinder()
        time_statistics = {}
        explored_counts = {}
        path_lengths = {}
        found_solution = {}
        space_usage = {}

        for name in names:
            times, counts, last = [], [], None
            for _ in range(self.iterations):
                result = finder.solve(name, maze, start, end)
                if not result["success"]:
                    return _error(result["error"])
                times.append(result["search_time"])
                counts.append(result["explored_nodes_count"])
                last = result
            times_arr = np.asarray(times, dtype=float)
            time_statistics[name] = {
                "mean": float(times_arr.mean()),
                "min": float(times_arr.min()),
                "max": float(times_arr.max()),
                "std": float(times_arr.std()),
                "iterations": self.iterations,
            }
            explored_counts[name] = int(round(float(np.mean(counts))))
            path_lengths[name] = int(last["path_length"])
            found_solution[name] = bool(last["found_solution"])
            space_usage[name] = {
                "peak_memory_bytes": self._measure_peak(finder, name, maze, start, end),
                "space_complexity": SPACE_COMPLEXITY[name],
                "time_complexity": TIME_COMPLEXITY[name],
            }

        recommendations = self._recommend(
            names, time_statistics, explored_counts, path_lengths, found_solution
        )
        return {
            "success": True,
            "error": None,
            "time_statistics": time_statistics,
            "explored_node_counts": explored_counts,
            "path_lengths": path_lengths,
            "found_solution": found_solution,
            "space_usage": space_usage,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        Path length is the shortest start-to-end distance. Branch points
        (3+ open neighbours) and dead ends (1 open neighbour, excluding the
        start and end) are counted separately. The score is the decision
        density (per open cell) scaled by a size factor, so smaller mazes
        score higher for the same density.

        Returns:
            dict with keys success, error, complexity_score, path_length,
            branch_points, dead_ends, difficulty_level, open_cells,
            start_point, end_point.
        """
        try:
            maze = prepare_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return _error(str(exc))
        rows, cols = maze.shape
        open_cells = [tuple(cell) for cell in np.argwhere(maze == PATH_VALUE).tolist()]
        if not open_cells:
            return _error("maze has no path cells")

        try:
            if start_point is None:
                start = open_cells[0]
            else:
                start_coords = to_point(start_point, "start_point")
                if not (0 <= start_coords[0] < rows and 0 <= start_coords[1] < cols) \
                        or maze[start_coords[0], start_coords[1]] != PATH_VALUE:
                    return _error("start_point must be an open cell inside the maze")
                start = (start_coords[0], start_coords[1])
            distances = self._bfs_distances(maze, start)
            if end_point is None:
                end = max(distances.items(), key=lambda item: item[1])[0]
            else:
                end_coords = to_point(end_point, "end_point")
                end = (end_coords[0], end_coords[1])
                if end not in distances:
                    return _error("end_point is not reachable from start_point")
        except (TypeError, ValueError) as exc:
            return _error(str(exc))

        path_length = distances[end]
        branch_points = 0
        dead_ends = 0
        for row, col in open_cells:
            degree = sum(
                1
                for d_row, d_col in DIRECTIONS
                if 0 <= row + d_row < rows
                and 0 <= col + d_col < cols
                and maze[row + d_row, col + d_col] == PATH_VALUE
            )
            if degree >= 3:
                branch_points += 1
            elif degree == 1 and (row, col) not in (start, end):
                dead_ends += 1

        density = (branch_points + dead_ends) / len(open_cells)
        score = round(100.0 * density * (1.0 + 10.0 / max(rows, cols)), 2)
        thresholds = DEFAULT_CONFIG["complexity_thresholds"]
        if score >= thresholds["hard"]:
            difficulty = "Hard"
        elif score >= thresholds["medium"]:
            difficulty = "Medium"
        else:
            difficulty = "Easy"

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "difficulty_level": difficulty,
            "open_cells": len(open_cells),
            "start_point": [int(start[0]), int(start[1])],
            "end_point": [int(end[0]), int(end[1])],
        }

    @staticmethod
    def _bfs_distances(maze, start):
        """Return a dict of BFS distances from start to reachable cells."""
        distances = {start: 0}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbor in open_neighbors(maze, current):
                if neighbor not in distances:
                    distances[neighbor] = distances[current] + 1
                    queue.append(neighbor)
        return distances

    @staticmethod
    def _measure_peak(finder, name, maze, start, end):
        """Return peak memory (bytes) allocated while running one search."""
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()
        try:
            baseline, _ = tracemalloc.get_traced_memory()
            finder.solve(name, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return int(max(0, peak - baseline))

    @staticmethod
    def _recommend(names, times, explored, lengths, found):
        """Build recommendations from measured performance data."""
        recommendations = []
        found_names = [name for name in names if found[name]]
        if not found_names:
            recommendations.append(
                "No algorithm found a path; check that the end point is "
                "reachable from the start point."
            )
            return recommendations

        shortest = min(lengths[name] for name in found_names)
        optimal = [name for name in found_names if lengths[name] == shortest]
        if any(name in ("bfs", "astar") for name in optimal):
            names_text = ", ".join(name.upper() for name in optimal)
            recommendations.append(
                f"Shortest path length is {shortest}; {names_text} found it. "
                "BFS and A* guarantee the shortest path. BFS suits multi-path "
                "mazes; A* suits complex mazes with a known target."
            )
        else:
            recommendations.append(
                f"DFS found a path of length {shortest}, but optimality is not "
                "guaranteed. Use BFS or A* when the shortest path is required."
            )

        fastest = min(found_names, key=lambda name: times[name]["mean"])
        recommendations.append(
            f"{fastest.upper()} had the lowest mean search time "
            f"({times[fastest]['mean']:.6f} s)."
        )

        if "astar" in names and "bfs" in names and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio <= 0.8:
                recommendations.append(
                    f"A* expanded {ratio:.0%} of the nodes BFS expanded; A* is "
                    "recommended for large or complex mazes with a known target."
                )
            else:
                recommendations.append(
                    f"A* expanded {ratio:.0%} of the nodes BFS expanded on this "
                    "maze; the heuristic gives little benefit here, so BFS is a "
                    "simple choice for small or open mazes."
                )

        if "dfs" in names and found.get("dfs"):
            if lengths["dfs"] > shortest:
                recommendations.append(
                    f"DFS path is {lengths['dfs'] - shortest} steps longer than the "
                    "shortest path; DFS suits single-path problems and low memory use."
                )
            else:
                recommendations.append(
                    "DFS found a shortest-length path here, but this is not "
                    "guaranteed in general; DFS is most useful when memory is limited."
                )
        return recommendations
