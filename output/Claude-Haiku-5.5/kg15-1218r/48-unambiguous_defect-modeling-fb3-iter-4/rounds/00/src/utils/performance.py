"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import OPEN, neighbors_of, parse_point
from maze_validator import MazeValidator, check_structure
from path_finder import PathFinder

ALL_ALGORITHMS = ("dfs", "bfs", "astar")


def default_endpoints(maze):
    """Return the first and last open cells (row-major) as [row, col] lists."""
    open_cells = np.argwhere(np.asarray(maze) == OPEN)
    if open_cells.size == 0:
        return None, None
    return open_cells[0].tolist(), open_cells[-1].tolist()


class PerformanceAnalyzer:
    """Runs several pathfinding algorithms repeatedly and compares them."""

    def __init__(self):
        self.path_finder = PathFinder()
        self.validator = MazeValidator()
        self.algorithms = list(ALL_ALGORITHMS)
        self.iterations = 1

    def compare_algorithms(self, maze_matrix, start_point=None, end_point=None,
                           algorithms=None, iterations=3):
        """Compare pathfinding algorithms on one maze.

        Returns a dict with keys: success, error, algorithms, iterations,
        time_statistics, explored_node_comparison, path_length_comparison,
        found_solution, recommended_algorithm, recommendations (list[str]).
        """
        arr, errors = check_structure(maze_matrix)
        if errors:
            return self._failure("; ".join(errors))

        names, error = self._normalize_algorithms(algorithms)
        if error:
            return self._failure(error)

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                or iterations < 1:
            return self._failure("iterations must be a positive integer")

        if start_point is None or end_point is None:
            default_start, default_end = default_endpoints(arr)
            if default_start is None:
                return self._failure("maze has no open cells")
            start_point = default_start if start_point is None else start_point
            end_point = default_end if end_point is None else end_point

        validation = self.validator.validate(arr, start_point, end_point)
        if not validation["valid"]:
            return self._failure(validation["error"])

        start = parse_point(start_point, "start_point")
        end = parse_point(end_point, "end_point")
        self.algorithms = names
        self.iterations = int(iterations)

        times = {name: [] for name in names}
        nodes = {name: [] for name in names}
        lengths = {}
        found = {}
        for _ in range(self.iterations):
            for name in names:
                res = self.path_finder.solve(name, arr, start, end)
                if not res["success"]:
                    return self._failure(res["error"])
                times[name].append(res["search_time"])
                nodes[name].append(res["explored_nodes_count"])
                lengths[name] = res["path_length"]
                found[name] = res["found_solution"]

        time_stats = {
            name: {
                "mean": float(np.mean(times[name])),
                "min": float(np.min(times[name])),
                "max": float(np.max(times[name])),
                "total": float(np.sum(times[name])),
            }
            for name in names
        }
        explored_stats = {
            name: {
                "mean": float(np.mean(nodes[name])),
                "min": int(np.min(nodes[name])),
                "max": int(np.max(nodes[name])),
            }
            for name in names
        }
        recommended, recommendations = self._recommend(
            names, time_stats, explored_stats, lengths, found
        )
        return {
            "success": True,
            "error": None,
            "algorithms": list(names),
            "iterations": self.iterations,
            "time_statistics": time_stats,
            "explored_node_comparison": explored_stats,
            "path_length_comparison": lengths,
            "found_solution": found,
            "recommended_algorithm": recommended,
            "recommendations": recommendations,
        }

    def format_report(self, result):
        """Render a comparison result dict as a human-readable text report."""
        if not result.get("success"):
            return f"Comparison failed: {result.get('error')}"
        lines = [f"Performance comparison ({result['iterations']} iteration(s))", ""]
        lines.append(f"{'Algorithm':<10}{'Mean time (s)':>16}{'Explored':>12}{'Path length':>14}{'Found':>8}")
        for name in result["algorithms"]:
            lines.append(
                f"{name:<10}"
                f"{result['time_statistics'][name]['mean']:>16.6f}"
                f"{result['explored_node_comparison'][name]['mean']:>12.1f}"
                f"{result['path_length_comparison'][name]:>14d}"
                f"{str(result['found_solution'][name]):>8}"
            )
        lines.append("")
        lines.append(f"Recommended algorithm: {result['recommended_algorithm']}")
        for item in result["recommendations"]:
            lines.append(f"- {item}")
        return "\n".join(lines)

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            algorithms = list(ALL_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return None, "algorithms must be a non-empty list of names"
        names = []
        for item in algorithms:
            name = str(item).strip().lower()
            if name not in ALL_ALGORITHMS:
                return None, f"unknown algorithm '{item}'; choose from {', '.join(ALL_ALGORITHMS)}"
            if name not in names:
                names.append(name)
        return names, None

    @staticmethod
    def _recommend(names, time_stats, explored_stats, lengths, found):
        found_names = [name for name in names if found[name]]
        if not found_names:
            return None, ["No algorithm found a path between the start and end points."]

        recommendations = []
        min_length = min(lengths[name] for name in found_names)
        optimal = [name for name in found_names if lengths[name] == min_length]
        recommended = min(optimal, key=lambda n: time_stats[n]["mean"])
        recommendations.append(
            f"Recommended algorithm: {recommended.upper()} (optimal path length "
            f"{min_length}, mean search time {time_stats[recommended]['mean']:.6f}s)"
        )
        for name in found_names:
            if lengths[name] > min_length:
                recommendations.append(
                    f"{name.upper()} returned a path of length {lengths[name]}, longer than "
                    f"the optimal {min_length}; prefer BFS or A* when the shortest path matters."
                )
        if "astar" in found_names and "bfs" in found_names:
            bfs_nodes = explored_stats["bfs"]["mean"]
            if bfs_nodes > 0:
                ratio = explored_stats["astar"]["mean"] / bfs_nodes
                recommendations.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS."
                )
        if "dfs" in found_names and recommended != "dfs":
            recommendations.append(
                "DFS uses less memory on single-path searches but does not guarantee shortest paths."
            )
        missing = [name for name in names if not found[name]]
        if missing:
            recommendations.append(
                f"No path found by: {', '.join(m.upper() for m in missing)}."
            )
        return recommended, recommendations

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "recommended_algorithm": None,
            "recommendations": [],
        }


class ComplexityEvaluator:
    """Computes structural statistics and a complexity score for a maze."""

    def __init__(self, maze_matrix=None):
        self.maze_matrix = maze_matrix

    def evaluate(self, maze_matrix=None):
        """Evaluate a maze.

        Returns a dict with keys: success, error, complexity_score (float),
        path_length (int), branch_points (int), dead_ends (int),
        difficulty_level (str), open_cells (int), shape (tuple), connected (bool).

        The score grows with maze size and structure:
        0.5 * path_length + branch_points + dead_ends + 0.05 * open_cells.
        """
        matrix = maze_matrix if maze_matrix is not None else self.maze_matrix
        arr, errors = check_structure(matrix)
        if errors:
            return {"success": False, "error": "; ".join(errors)}

        open_mask = arr == OPEN
        open_cells = int(np.count_nonzero(open_mask))
        branch_points = 0
        dead_ends = 0
        for row, col in np.argwhere(open_mask):
            degree = len(neighbors_of(arr, (int(row), int(col))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        path_length = 0
        connected = False
        start, end = default_endpoints(arr)
        if start is not None:
            result = PathFinder().solve("bfs", arr, start, end)
            if result["success"] and result["found_solution"]:
                path_length = result["path_length"]
                connected = True

        score = round(
            0.5 * path_length + branch_points + dead_ends + 0.05 * open_cells, 2
        )
        if score < 30:
            difficulty = "Easy"
        elif score < 80:
            difficulty = "Medium"
        elif score < 160:
            difficulty = "Hard"
        else:
            difficulty = "Expert"

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "difficulty_level": difficulty,
            "open_cells": open_cells,
            "shape": tuple(int(x) for x in arr.shape),
            "connected": connected,
        }
