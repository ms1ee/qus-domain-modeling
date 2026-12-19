"""Algorithm comparison and maze complexity evaluation."""

import numpy as np

from algorithms.grid_utils import (
    farthest_cell,
    normalize_algorithm_name,
    parse_point,
    validate_maze_array,
)
from config import (
    A_STAR_EFFICIENCY_RATIO,
    DEFAULT_ITERATIONS,
    DIFFICULTY_LEVELS,
    PATH,
    SUPPORTED_SOLVERS,
)
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case (stack); typically the lowest memory use",
    "bfs": "O(V) worst case (queue); frontier grows with the wavefront",
    "astar": "O(V) worst case (open set plus cost maps)",
}


def _stats(values):
    arr = np.asarray(values, dtype=float)
    return {
        "mean": float(arr.mean()),
        "min": float(arr.min()),
        "max": float(arr.max()),
        "std": float(arr.std()),
    }


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(
        self, maze_matrix, start_point, end_point, algorithms, iterations=DEFAULT_ITERATIONS
    ):
        """Benchmark several solvers on the same maze.

        Returns:
            dict with success, error, time_stats, explored_nodes, path_length,
            space_usage, space_complexity, algorithms (per-algorithm details),
            report (text) and recommendations (list of str).
        """
        try:
            maze = validate_maze_array(maze_matrix)
            if not isinstance(algorithms, (list, tuple)) or not algorithms:
                raise ValueError("algorithms must be a non-empty list")
            names = []
            for algorithm in algorithms:
                name = normalize_algorithm_name(algorithm, SUPPORTED_SOLVERS)
                if name not in names:
                    names.append(name)
            if (
                isinstance(iterations, bool)
                or not isinstance(iterations, (int, np.integer))
                or iterations < 1
            ):
                raise ValueError("iterations must be a positive integer")
            parse_point(start_point, maze.shape, "start_point")
            parse_point(end_point, maze.shape, "end_point")
        except (TypeError, ValueError) as exc:
            return self._comparison_failure(str(exc))

        details = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                result = self._finder.solve(name, maze, start_point, end_point)
                if result["error"]:
                    return self._comparison_failure(
                        f"{name} failed: {result['error']}"
                    )
                times.append(result["search_time"])
                last = result
            details[name] = {
                "found_solution": last["found_solution"],
                "search_time": _stats(times),
                "explored_nodes": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "max_frontier_size": last["max_frontier_size"],
                "space_complexity": SPACE_COMPLEXITY[name],
            }

        time_stats = {name: details[name]["search_time"] for name in names}
        explored = {name: details[name]["explored_nodes"] for name in names}
        path_lengths = {name: details[name]["path_length"] for name in names}
        space_usage = {name: details[name]["max_frontier_size"] for name in names}
        space_complexity = {name: SPACE_COMPLEXITY[name] for name in names}
        recommendations = self._build_recommendations(details)
        report = self._build_report(details, recommendations, int(iterations))

        return {
            "success": True,
            "error": None,
            "time_stats": time_stats,
            "explored_nodes": explored,
            "path_length": path_lengths,
            "space_usage": space_usage,
            "space_complexity": space_complexity,
            "algorithms": details,
            "report": report,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        The main path is the shortest path from the first open cell to the open
        cell farthest from it. Branch points (3+ open neighbours) and dead ends
        (1 open neighbour) are counted separately and are not part of the path
        length. The score (0-100) combines path ratio and branch/dead-end density.

        Returns:
            dict with success, error, complexity_score, difficulty, path_length,
            branch_points, dead_ends, open_cells and details.
        """
        try:
            maze = validate_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._complexity_failure(str(exc))

        open_mask = maze == PATH
        open_cells = int(np.sum(open_mask))
        if open_cells == 0:
            return self._complexity_failure("maze contains no path cells")

        padded = np.pad(open_mask.astype(np.int32), 1, mode="constant")
        degree = (
            padded[:-2, 1:-1]
            + padded[2:, 1:-1]
            + padded[1:-1, :-2]
            + padded[1:-1, 2:]
        )[open_mask]
        branch_points = int(np.sum(degree >= 3))
        dead_ends = int(np.sum(degree == 1))

        first = np.argwhere(open_mask)[0]
        start = (int(first[0]), int(first[1]))
        _, steps = farthest_cell(maze, start)
        path_length = steps + 1

        path_ratio = min(1.0, 2.0 * path_length / open_cells)
        branch_density = min(1.0, 4.0 * branch_points / open_cells)
        dead_density = min(1.0, 4.0 * dead_ends / open_cells)
        score = round(
            100.0 * (0.5 * path_ratio + 0.25 * branch_density + 0.25 * dead_density), 2
        )
        difficulty = DIFFICULTY_LEVELS[-1][1]
        for limit, label in DIFFICULTY_LEVELS:
            if score < limit:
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
            "open_cells": open_cells,
            "details": {
                "maze_shape": [int(maze.shape[0]), int(maze.shape[1])],
                "path_ratio": round(path_ratio, 4),
                "branch_density": round(branch_density, 4),
                "dead_end_density": round(dead_density, 4),
            },
        }

    @staticmethod
    def _build_recommendations(details):
        recommendations = []
        found = {name: info for name, info in details.items() if info["found_solution"]}
        if not found:
            return [
                "No algorithm found a path; verify that the end point is reachable from the start point."
            ]

        shortest = min(info["path_length"] for info in found.values())
        if "bfs" in found:
            recommendations.append(
                f"BFS guarantees the shortest path (length {found['bfs']['path_length']}); "
                "use it when optimal paths are required, especially in multi-path mazes."
            )
        if "astar" in found:
            astar_explored = found["astar"]["explored_nodes"]
            if "bfs" in found and found["bfs"]["explored_nodes"] > 0:
                bfs_explored = found["bfs"]["explored_nodes"]
                ratio = astar_explored / bfs_explored
                if ratio <= A_STAR_EFFICIENCY_RATIO:
                    recommendations.append(
                        f"A* found an optimal path while exploring {ratio * 100:.1f}% of the nodes "
                        "BFS explored; prefer A* for large or complex mazes."
                    )
                else:
                    recommendations.append(
                        f"A* explored {ratio * 100:.1f}% of BFS's nodes on this maze; its "
                        "advantage is small here, so A* suits larger or more complex mazes."
                    )
            else:
                recommendations.append(
                    "A* returns an optimal path with heuristic guidance; it is most useful "
                    "on larger mazes and has overhead on small, simple ones."
                )
        if "dfs" in found:
            dfs_length = found["dfs"]["path_length"]
            if dfs_length > shortest:
                recommendations.append(
                    f"DFS found a path of length {dfs_length}, longer than the optimal {shortest}; "
                    "it suits single-path mazes with low memory use but does not guarantee the shortest path."
                )
            else:
                recommendations.append(
                    "DFS happened to find an optimal path on this maze, but this is not guaranteed."
                )

        fastest = min(found, key=lambda name: found[name]["search_time"]["mean"])
        recommendations.append(
            f"{fastest.upper()} had the lowest mean search time "
            f"({found[fastest]['search_time']['mean']:.6f}s) on this maze."
        )
        return recommendations

    @staticmethod
    def _build_report(details, recommendations, iterations):
        lines = [f"Algorithm performance comparison ({iterations} iteration(s))", ""]
        header = f"{'Algorithm':<10}{'Mean time (s)':>16}{'Explored':>12}{'Path length':>14}{'Max frontier':>15}"
        lines.append(header)
        lines.append("-" * len(header))
        for name, info in details.items():
            lines.append(
                f"{name.upper():<10}{info['search_time']['mean']:>16.6f}"
                f"{info['explored_nodes']:>12}{info['path_length']:>14}"
                f"{info['max_frontier_size']:>15}"
            )
        lines.append("")
        lines.append("Space complexity:")
        for name, info in details.items():
            lines.append(f"  {name.upper()}: {info['space_complexity']}")
        lines.append("")
        lines.append("Recommendations:")
        for item in recommendations:
            lines.append(f"  - {item}")
        return "\n".join(lines)

    @staticmethod
    def _comparison_failure(message):
        return {
            "success": False,
            "error": message,
            "time_stats": {},
            "explored_nodes": {},
            "path_length": {},
            "space_usage": {},
            "space_complexity": {},
            "algorithms": {},
            "report": "",
            "recommendations": [],
        }

    @staticmethod
    def _complexity_failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": None,
            "difficulty": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "details": {},
        }
