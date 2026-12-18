"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import bfs_distances, prepare_search
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


def _comparison_error(message):
    return {
        "success": False,
        "error_message": message,
        "time_statistics": {},
        "explored_node_counts": {},
        "path_lengths": {},
        "recommendations": [],
        "report": "",
    }


def _complexity_error(message):
    return {
        "success": False,
        "error_message": message,
        "complexity_score": 0.0,
        "path_length": 0,
        "branch_points": 0,
        "dead_ends": 0,
        "difficulty_level": "Unknown",
    }


class PerformanceAnalyzer:
    """Benchmarks pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, iterations=5, path_finder=None):
        self.iterations = iterations
        self.path_finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None):
        """Run each algorithm repeatedly and build a comparison report."""
        if algorithms is None:
            algorithms = list(SUPPORTED_ALGORITHMS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            return _comparison_error("algorithms must be a list of algorithm names")
        names = []
        for algorithm in algorithms:
            if not isinstance(algorithm, str) or algorithm.lower() not in SUPPORTED_ALGORITHMS:
                return _comparison_error(
                    f"unsupported algorithm {algorithm!r}; choose from {SUPPORTED_ALGORITHMS}")
            names.append(algorithm.lower())
        names = list(dict.fromkeys(names))
        if len(names) < 2:
            return _comparison_error("at least two distinct algorithms are required for comparison")

        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, (int, np.integer)) or runs < 1:
            return _comparison_error("iterations must be a positive integer")
        runs = int(runs)

        maze, start, end, error = prepare_search(maze_matrix, start_point, end_point)
        if error is not None:
            return _comparison_error(error)

        time_statistics = {}
        explored_counts = {}
        path_lengths = {}
        found_map = {}
        for name in names:
            durations = []
            last = None
            for _ in range(runs):
                result = self.path_finder.solve(name, maze, list(start), list(end))
                if not result["success"]:
                    return _comparison_error(f"{name}: {result['error_message']}")
                durations.append(result["search_time"])
                last = result
            times = np.asarray(durations, dtype=float)
            time_statistics[name] = {
                "mean": float(times.mean()),
                "min": float(times.min()),
                "max": float(times.max()),
                "std": float(times.std()),
                "iterations": runs,
            }
            explored_counts[name] = int(last["explored_nodes_count"])
            path_lengths[name] = int(last["path_length"])
            found_map[name] = bool(last["found_solution"])

        recommendations = self._recommend(names, time_statistics, explored_counts,
                                          path_lengths, found_map)
        report = self._format_report(names, time_statistics, explored_counts,
                                     path_lengths, found_map, recommendations)
        return {
            "success": True,
            "error_message": None,
            "time_statistics": time_statistics,
            "explored_node_counts": explored_counts,
            "path_lengths": path_lengths,
            "found_solution": found_map,
            "recommendations": recommendations,
            "report": report,
        }

    @staticmethod
    def _recommend(names, time_statistics, explored, lengths, found_map):
        recommendations = []
        found = [name for name in names if found_map[name]]
        if not found:
            recommendations.append(
                "No algorithm found a path; the maze may be disconnected or "
                "the start and end points may be unreachable.")
            return recommendations

        shortest = min(lengths[name] for name in found)
        optimal = [name for name in found if lengths[name] == shortest]
        best_optimal = min(optimal, key=lambda n: time_statistics[n]["mean"])
        recommendations.append(
            f"Recommended for shortest paths (length {shortest}): {best_optimal} "
            f"(mean time {time_statistics[best_optimal]['mean']:.6f}s).")

        fastest = min(found, key=lambda n: time_statistics[n]["mean"])
        recommendations.append(
            f"Fastest overall in this maze: {fastest} "
            f"(mean time {time_statistics[fastest]['mean']:.6f}s).")

        for name in found:
            if name not in optimal:
                recommendations.append(
                    f"{name} returned a longer path ({lengths[name]} vs shortest {shortest}); "
                    "avoid it when the shortest path matters.")

        if "astar" in found and "bfs" in found and explored.get("bfs", 0) > 0:
            ratio = explored["astar"] / explored["bfs"]
            recommendations.append(
                f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")

        for name in names:
            if not found_map[name]:
                recommendations.append(f"{name} did not find a path.")
        return recommendations

    @staticmethod
    def _format_report(names, time_statistics, explored, lengths, found_map, recommendations):
        lines = ["Algorithm comparison report", "=" * 27]
        lines.append(f"{'algorithm':<10}{'mean_time(s)':>16}{'explored':>12}"
                     f"{'path_length':>14}{'found':>8}")
        for name in names:
            lines.append(
                f"{name:<10}{time_statistics[name]['mean']:>16.6f}{explored[name]:>12}"
                f"{lengths[name]:>14}{str(found_map[name]):>8}")
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {item}" for item in recommendations)
        return "\n".join(lines)

    def assess_complexity(self, maze_matrix):
        """Evaluate structural complexity of a maze.

        The path is measured from the first open cell to the farthest
        reachable cell. The score combines path length, branch points and
        dead ends, so larger mazes receive higher scores.
        """
        maze, error = _check_maze(maze_matrix)
        if error is not None:
            return _complexity_error(error)
        open_mask = maze == 0
        if not open_mask.any():
            return _complexity_error("maze has no open cells")

        start = tuple(int(x) for x in np.argwhere(open_mask)[0])
        distances = bfs_distances(maze, start)
        farthest = max(distances, key=distances.get)
        path_length = int(distances[farthest]) + 1

        padded = np.pad(open_mask.astype(np.int32), 1)
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])
        degrees = degree[open_mask]
        branch_points = int(np.count_nonzero(degrees >= 3))
        dead_ends = int(np.count_nonzero(degrees == 1))

        score = round(0.4 * path_length + 0.3 * branch_points + 0.3 * dead_ends, 2)
        if score < 50:
            difficulty = "Easy"
        elif score < 150:
            difficulty = "Medium"
        elif score < 300:
            difficulty = "Hard"
        else:
            difficulty = "Expert"

        return {
            "success": True,
            "error_message": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "open_cells": int(np.count_nonzero(open_mask)),
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
        }


def _check_maze(maze_matrix):
    from algorithms.common import check_matrix
    return check_matrix(maze_matrix)
