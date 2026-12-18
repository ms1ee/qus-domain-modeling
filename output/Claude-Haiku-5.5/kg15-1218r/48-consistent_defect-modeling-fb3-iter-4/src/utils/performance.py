"""Algorithm performance comparison and maze complexity evaluation."""

import math

import numpy as np

from algorithms.common import (bfs_distances, farthest_cell, normalize_point,
                               prepare_search)
from path_finder import SOLVERS, PathFinder, normalize_algorithm_name

SPACE_COMPLEXITY = {
    "dfs": "O(V) auxiliary space: explicit stack plus visited matrix and parent links",
    "bfs": "O(V) auxiliary space: FIFO queue plus visited matrix and parent links",
    "astar": "O(V) auxiliary space: open heap, g-score map, closed set and parent links",
}


class PerformanceAnalyzer:
    """Runs several pathfinders repeatedly and builds a comparison report."""

    def __init__(self):
        self.iterations = 1
        self.algorithms = []
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Compare pathfinding algorithms on one maze.

        Args:
            maze_matrix: maze (0 = path, 1 = wall).
            start_point, end_point: [row, col] coordinates.
            algorithms: list of names such as ["dfs", "bfs", "astar"].
            iterations: number of timed repetitions per algorithm (>= 1).

        Returns:
            dict with success, time_statistics, explored_node_comparison,
            path_length_comparison, space_complexity, recommendations
            (list[str]) and error_message.
        """
        try:
            _, start, end = prepare_search(maze_matrix, start_point, end_point)
            if not isinstance(algorithms, (list, tuple)) or not algorithms:
                raise ValueError("algorithms must be a non-empty list")
            names = []
            for algorithm in algorithms:
                key = normalize_algorithm_name(algorithm)
                if key is None:
                    raise ValueError(f"unsupported algorithm {algorithm!r}")
                names.append(key)
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
                raise ValueError("iterations must be an integer")
            if iterations <= 0:
                raise ValueError("iterations must be a positive integer")
        except ValueError as exc:
            return {"success": False, "error_message": str(exc),
                    "time_statistics": {}, "explored_node_comparison": {},
                    "path_length_comparison": {}, "space_complexity": {},
                    "recommendations": []}

        self.iterations = int(iterations)
        self.algorithms = names
        time_stats, explored, lengths = {}, {}, {}
        for name in names:
            times = []
            first = None
            for _ in range(self.iterations):
                result = self._finder.solve(name, maze_matrix, list(start), list(end))
                if first is None:
                    first = result
                times.append(result["search_time"])
            samples = np.array(times, dtype=np.float64)
            time_stats[name] = {
                "mean": float(samples.mean()),
                "min": float(samples.min()),
                "max": float(samples.max()),
                "std": float(samples.std()),
                "iterations": self.iterations,
            }
            explored[name] = int(first["explored_nodes_count"])
            lengths[name] = int(first["path_length"])

        space = {name: {"description": SPACE_COMPLEXITY[name],
                        "nodes_stored_upper_bound": explored[name]}
                 for name in names}
        return {
            "success": True,
            "error_message": None,
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "space_complexity": space,
            "recommendations": self._build_recommendations(time_stats, explored, lengths),
        }

    @staticmethod
    def _build_recommendations(time_stats, explored, lengths):
        recs = []
        found = {name: length for name, length in lengths.items() if length > 0}
        if not found:
            return ["No algorithm found a path between the start and end points; "
                    "check the maze connectivity before choosing an algorithm."]

        shortest = min(found.values())
        optimal = sorted(name for name, length in found.items() if length == shortest)
        recs.append(f"Shortest path length is {shortest} cells; algorithms returning "
                    f"an optimal path: {', '.join(optimal)}.")
        if "bfs" in found:
            recs.append("BFS guarantees the shortest path and is recommended for "
                        "multi-path mazes where optimality matters.")
        if "astar" in found and "bfs" in found and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            recs.append(f"A* explored {explored['astar']} nodes versus "
                        f"{explored['bfs']} for BFS ({ratio:.0%}) while keeping the "
                        "optimal length; it is recommended for complex or large mazes.")
        if "dfs" in found and found["dfs"] > shortest:
            recs.append(f"DFS returned a {found['dfs']}-cell path, "
                        f"{found['dfs'] - shortest} cells longer than optimal; use it when "
                        "any valid path is acceptable and memory is limited.")
        fastest = min(found, key=lambda n: time_stats[n]["mean"])
        recs.append(f"Fastest mean search time: {fastest} "
                    f"({time_stats[fastest]['mean']:.6f} s).")
        fewest = min(found, key=lambda n: explored[n])
        recs.append(f"Fewest explored nodes: {fewest} ({explored[fewest]} nodes).")
        return recs


class ComplexityEvaluator:
    """Scores how structurally complex a maze is."""

    def __init__(self):
        self.evaluation_method = "density-path-size"

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        The score combines branch/dead-end density and the solution-path ratio,
        scaled by sqrt(10 / max(rows, cols)) so that smaller mazes with the same
        structure score higher. Branch points and dead ends are counted over
        open cells only.

        Returns:
            dict with success, complexity_score, path_length, branch_point_count,
            dead_end_count, difficulty_level, open_cell_count and error_message.
        """
        try:
            maze, _, _ = prepare_search(maze_matrix, [0, 0], [0, 0]) \
                if False else (maze_matrix, None, None)
            from algorithms.common import check_maze_matrix
            error = check_maze_matrix(maze_matrix)
            if error:
                raise ValueError(error)
            rows, cols = maze_matrix.shape
            open_mask = maze_matrix == 0
            open_count = int(open_mask.sum())
            if open_count == 0:
                raise ValueError("maze has no path cells")

            if start_point is None:
                start = tuple(int(v) for v in np.argwhere(open_mask)[0])
            else:
                start = normalize_point(start_point, rows, cols, "start_point")
            if maze_matrix[start] != 0:
                raise ValueError("start point is a wall")
            dist = bfs_distances(maze_matrix, start)
            if end_point is None:
                end = farthest_cell(dist)
            else:
                end = normalize_point(end_point, rows, cols, "end_point")
            if dist[end] < 0:
                raise ValueError("end point is unreachable from start point")
        except ValueError as exc:
            return {"success": False, "error_message": str(exc),
                    "complexity_score": None, "path_length": None,
                    "branch_point_count": None, "dead_end_count": None,
                    "difficulty_level": None, "open_cell_count": None}

        padded = np.pad(open_mask.astype(np.int64), 1)
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:]) * open_mask
        branch_points = int(np.sum(open_mask & (degree >= 3)))
        dead_ends = int(np.sum(open_mask & (degree == 1)))
        path_length = int(dist[end]) + 1

        density = (branch_points + dead_ends) / open_count
        path_ratio = path_length / open_count
        size_factor = math.sqrt(10.0 / max(rows, cols))
        score = round(100.0 * (density + path_ratio) / 2.0 * size_factor, 2)

        if score < 20:
            difficulty = "Easy"
        elif score < 35:
            difficulty = "Medium"
        elif score < 50:
            difficulty = "Hard"
        else:
            difficulty = "Expert"

        return {
            "success": True,
            "error_message": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_point_count": branch_points,
            "dead_end_count": dead_ends,
            "difficulty_level": difficulty,
            "open_cell_count": open_count,
        }
