"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from config import DEFAULT_SETTINGS
from maze_utils import (bfs_distances, count_open_neighbors,
                        prepare_search_inputs, to_maze_array)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on a maze."""

    def __init__(self, path_finder=None):
        self.iterations = 1
        self.path_finder = path_finder if path_finder is not None else PathFinder()

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "time_statistics": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "found_solution": False,
            "recommended_algorithm": None,
            "recommendations": [],
        }

    def _normalize_algorithms(self, algorithms):
        if algorithms is None:
            algorithms = list(PathFinder.SUPPORTED_ALGORITHMS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            raise TypeError("algorithms must be a list of algorithm names")
        if not algorithms:
            raise ValueError("algorithms list must not be empty")
        names = []
        for algorithm in algorithms:
            if not isinstance(algorithm, str):
                raise TypeError("algorithm names must be strings")
            name = algorithm.strip().lower()
            if name not in PathFinder.SUPPORTED_ALGORITHMS:
                raise ValueError(f"unsupported algorithm '{algorithm}'")
            if name not in names:
                names.append(name)
        return names

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=3):
        """Run each algorithm several times and build a performance report.

        Returns a dict containing time_statistics, explored_nodes_comparison,
        path_length_comparison, recommended_algorithm and recommendations
        (list of str).
        """
        try:
            maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
            names = self._normalize_algorithms(algorithms)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            return self._failure("iterations must be an integer")
        if iterations < 1:
            return self._failure("iterations must be at least 1")

        self.iterations = int(iterations)
        time_stats, explored, lengths, found = {}, {}, {}, {}
        for name in names:
            times, counts, last = [], [], None
            for _ in range(self.iterations):
                result = self.path_finder.solve(name, maze, start, end)
                if result["error"]:
                    return self._failure(result["error"])
                times.append(result["search_time"])
                counts.append(result["explored_nodes_count"])
                last = result
            times_arr = np.asarray(times, dtype=float)
            time_stats[name] = {
                "mean": float(times_arr.mean()),
                "min": float(times_arr.min()),
                "max": float(times_arr.max()),
            }
            explored[name] = float(np.mean(counts))
            lengths[name] = int(last["path_length"])
            found[name] = bool(last["found_solution"])

        recommended, recommendations = self._recommend(
            names, found, lengths, explored, time_stats)
        return {
            "success": True,
            "error": None,
            "time_statistics": time_stats,
            "explored_nodes_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": all(found.values()),
            "recommended_algorithm": recommended,
            "recommendations": recommendations,
        }

    @staticmethod
    def _recommend(names, found, lengths, explored, time_stats):
        found_names = [n for n in names if found[n]]
        if not found_names:
            return None, ["No algorithm found a path between start and end; "
                          "check the maze connectivity."]
        shortest = min(lengths[n] for n in found_names)
        optimal = [n for n in found_names if lengths[n] == shortest]
        best = min(optimal, key=lambda n: (explored[n], time_stats[n]["mean"]))

        recommendations = [
            f"Recommended algorithm: {best} (path length {shortest}, "
            f"mean explored nodes {explored[best]:.1f}, "
            f"mean time {time_stats[best]['mean']:.6f}s)."
        ]
        for name in found_names:
            if lengths[name] > shortest:
                recommendations.append(
                    f"{name} does not guarantee an optimal path: length "
                    f"{lengths[name]} versus optimal {shortest}.")
        if "astar" in explored and "bfs" in explored and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"] * 100.0
            recommendations.append(
                f"A* explored {ratio:.1f}% of the nodes explored by BFS.")
        if len(found_names) < len(names):
            missing = [n for n in names if not found[n]]
            recommendations.append(f"No path found by: {', '.join(missing)}.")
        recommendations.append(
            "Use dfs for low-memory single-path search, bfs for shortest paths in "
            "multi-path mazes, and astar for large or complex mazes.")
        return best, recommendations


class ComplexityEvaluator:
    """Computes structural statistics and a complexity score for a maze."""

    def __init__(self, scoring_weights=None):
        self.scoring_weights = dict(DEFAULT_SETTINGS["complexity_weights"])
        if scoring_weights:
            self.scoring_weights.update(scoring_weights)
        self.thresholds = dict(DEFAULT_SETTINGS["difficulty_thresholds"])

    def _difficulty(self, score):
        if score < self.thresholds["easy"]:
            return "easy"
        if score < self.thresholds["medium"]:
            return "medium"
        if score < self.thresholds["hard"]:
            return "hard"
        return "expert"

    def evaluate(self, maze_matrix):
        """Evaluate a maze.

        Returns a dict with keys success, error, complexity_score, path_length
        (number of coordinates on the longest shortest path between the two
        farthest open cells, matching the solver convention), branch_points,
        dead_ends, difficulty_level, open_cells and statistics.
        """
        try:
            maze = to_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "complexity_score": 0.0,
                    "path_length": 0, "branch_points": 0, "dead_ends": 0,
                    "difficulty_level": None, "open_cells": 0, "statistics": {}}

        open_mask = maze == 0
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            return {"success": False, "error": "maze has no open cells (path)",
                    "complexity_score": 0.0, "path_length": 0, "branch_points": 0,
                    "dead_ends": 0, "difficulty_level": None, "open_cells": 0,
                    "statistics": {}}

        branch_points = 0
        dead_ends = 0
        for row, col in np.argwhere(open_mask):
            degree = count_open_neighbors(maze, int(row), int(col))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        first = tuple(int(v) for v in np.argwhere(open_mask)[0])
        dist_first = bfs_distances(maze, first)
        far_a = tuple(int(v) for v in np.unravel_index(np.argmax(dist_first),
                                                       dist_first.shape))
        dist_a = bfs_distances(maze, far_a)
        steps = int(dist_a.max())
        path_length = steps + 1
        reachable = int((dist_a >= 0).sum())

        weights = self.scoring_weights
        raw = (weights["size"] * open_cells
               + weights["path_length"] * path_length
               + weights["branch_points"] * branch_points
               + weights["dead_ends"] * dead_ends)
        score = round(float(raw), 2)
        difficulty = self._difficulty(score)

        statistics = {
            "rows": int(maze.shape[0]),
            "columns": int(maze.shape[1]),
            "open_cells": open_cells,
            "wall_cells": int(maze.size - open_cells),
            "reachable_cells": reachable,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
        }
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "open_cells": open_cells,
            "statistics": statistics,
        }
