"""Performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.base import (
    bfs_distances,
    ensure_maze_array,
    find_farthest_cell,
    normalize_point,
    open_neighbors,
    prepare_search,
)
from config import COMPLEXITY_WEIGHTS, DIFFICULTY_THRESHOLDS
from path_finder import PathFinder


SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case for stack and parent map; usually the lowest "
           "memory use when a single path is enough",
    "bfs": "O(V) for the queue, visited set and parent map (frontier grows "
           "with the wave of search)",
    "astar": "O(V) for g-scores, parent map and open set, plus O(V log V) "
             "heap operations",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self, path_finder=None):
        """Create an analyzer.

        Args:
            path_finder: optional PathFinder instance to reuse.
        """
        self._finder = path_finder if path_finder is not None else PathFinder()

    # ------------------------------------------------------------------
    # Algorithm comparison
    # ------------------------------------------------------------------
    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run several algorithms repeatedly and build a comparison report.

        Args:
            maze_matrix: 0/1 numpy array.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.
            algorithms: list of algorithm names, e.g. ["dfs", "bfs", "astar"].
            iterations: positive number of timing repetitions per algorithm.

        Returns:
            dict with success, error, algorithms (per-algorithm statistics),
            time_comparison, explored_comparison, path_length_comparison,
            space_complexity, recommendations (list[str]) and report (text).
        """
        failure = {
            "success": False,
            "error": None,
            "algorithms": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
            "report": "",
        }

        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            failure["error"] = "algorithms must be a non-empty list of algorithm names"
            return failure
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            failure["error"] = f"iterations must be a positive integer, got {iterations!r}"
            return failure

        keys = []
        for name in algorithms:
            key = PathFinder.resolve_algorithm(name)
            if key is None:
                failure["error"] = f"unsupported algorithm {name!r}; choose from dfs, bfs, astar"
                return failure
            if key not in keys:
                keys.append(key)

        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            failure["error"] = str(exc)
            return failure

        stats = {}
        for key in keys:
            times, explored, lengths = [], [], []
            found_all = True
            error = None
            for _ in range(int(iterations)):
                result = self._finder.solve(key, maze, start, end)
                if not result["found_solution"]:
                    found_all = False
                    error = result.get("error")
                times.append(result["search_time"])
                explored.append(result["explored_nodes_count"])
                lengths.append(result["path_length"])
            stats[key] = {
                "algorithm": key,
                "found_solution": found_all,
                "iterations": int(iterations),
                "average_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "std_time": float(np.std(times)),
                "average_explored_nodes": float(np.mean(explored)),
                "path_length": int(lengths[-1]),
                "space_complexity": SPACE_COMPLEXITY[key],
                "error": error,
            }

        found_stats = {k: v for k, v in stats.items() if v["found_solution"]}
        shortest = min((v["path_length"] for v in found_stats.values()), default=None)
        recommendations = self._build_recommendations(stats, shortest)

        time_comparison = {k: v["average_time"] for k, v in stats.items()}
        explored_comparison = {k: v["average_explored_nodes"] for k, v in stats.items()}
        path_comparison = {k: v["path_length"] for k, v in stats.items()}
        space_comparison = {k: v["space_complexity"] for k, v in stats.items()}

        report = self._format_report(stats, shortest, recommendations)

        return {
            "success": True,
            "error": None,
            "algorithms": stats,
            "time_comparison": time_comparison,
            "explored_comparison": explored_comparison,
            "path_length_comparison": path_comparison,
            "space_complexity": space_comparison,
            "recommendations": recommendations,
            "report": report,
        }

    @staticmethod
    def _build_recommendations(stats, shortest):
        """Derive human-readable recommendations from measured statistics."""
        found = {k: v for k, v in stats.items() if v["found_solution"]}
        if not found:
            return ["No algorithm found a path between start and end; "
                    "check that the maze is connected."]

        recs = []
        fastest = min(found, key=lambda k: found[k]["average_time"])
        recs.append(
            f"Fastest average search time: {fastest} "
            f"({found[fastest]['average_time']:.6f} s)."
        )
        fewest = min(found, key=lambda k: found[k]["average_explored_nodes"])
        recs.append(
            f"Fewest explored nodes: {fewest} "
            f"({found[fewest]['average_explored_nodes']:.1f} nodes on average)."
        )

        optimal = [k for k in found if found[k]["path_length"] == shortest]
        recs.append(
            f"Shortest path length is {shortest} node(s); achieved by: {', '.join(optimal)}."
        )

        if "bfs" in found and "astar" in found:
            bfs_explored = found["bfs"]["average_explored_nodes"]
            astar_explored = found["astar"]["average_explored_nodes"]
            if bfs_explored > 0:
                ratio = astar_explored / bfs_explored
                if ratio <= 0.8:
                    recs.append(
                        f"A* explored {100 * (1 - ratio):.0f}% fewer nodes than BFS while "
                        "returning a path of the same length; prefer A* for large or complex mazes."
                    )
                else:
                    recs.append(
                        "A* saved little exploration over BFS on this maze; BFS is a simple, "
                        "adequate choice for small or open mazes."
                    )

        if "dfs" in found and shortest is not None:
            dfs_length = found["dfs"]["path_length"]
            if dfs_length > shortest:
                recs.append(
                    f"DFS path is longer than the shortest path ({dfs_length} vs {shortest}); "
                    "use BFS or A* when optimality matters. DFS is still memory-light for "
                    "finding any single path."
                )
            else:
                recs.append(
                    "DFS found an optimal-length path on this maze, but this is not guaranteed "
                    "in general; use BFS or A* for shortest-path guarantees."
                )

        if "astar" in optimal:
            overall = "astar"
        elif "bfs" in optimal:
            overall = "bfs"
        else:
            overall = optimal[0]
        recs.append(
            f"Overall recommendation: {overall} for reliable, shortest-path results."
        )
        return recs

    @staticmethod
    def _format_report(stats, shortest, recommendations):
        """Create a plain-text comparison report."""
        lines = ["Algorithm performance comparison", "=" * 34]
        header = f"{'algorithm':<10}{'avg time (s)':>16}{'explored':>12}{'path len':>10}  found"
        lines.append(header)
        for key, value in stats.items():
            lines.append(
                f"{key:<10}{value['average_time']:>16.6f}"
                f"{value['average_explored_nodes']:>12.1f}"
                f"{value['path_length']:>10}  {value['found_solution']}"
            )
        lines.append(f"Shortest known path length: {shortest}")
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {text}" for text in recommendations)
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Complexity evaluation
    # ------------------------------------------------------------------
    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate a maze's complexity.

        The score combines the shortest path length, the number of branch
        points (open cells with 3 or more open neighbours), the number of
        dead ends (open cells with exactly 1 open neighbour) and the number
        of open cells, using the weights in config.COMPLEXITY_WEIGHTS.
        Larger mazes therefore receive higher scores.

        Args:
            maze_matrix: 0/1 numpy array.
            start_point: optional [row, col]; defaults to the first open cell.
            end_point: optional [row, col]; defaults to the cell farthest from start.

        Returns:
            dict with success, error, complexity_score, path_length,
            branch_points, dead_ends, open_cells, difficulty_level,
            shape, start_point and end_point.
        """
        failure = {
            "success": False,
            "error": None,
            "complexity_score": None,
            "path_length": None,
            "branch_points": None,
            "dead_ends": None,
            "open_cells": None,
            "difficulty_level": None,
            "shape": None,
            "start_point": None,
            "end_point": None,
        }
        try:
            maze = ensure_maze_array(maze_matrix)
        except ValueError as exc:
            failure["error"] = str(exc)
            return failure

        open_mask = maze == 0
        failure["shape"] = list(maze.shape)
        if not open_mask.any():
            failure["error"] = "maze contains no passable cells"
            return failure

        try:
            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start = [int(first[0]), int(first[1])]
            else:
                start = self._validated_open_point(open_mask, start_point, "start_point")
            if end_point is None:
                end = find_farthest_cell(open_mask, start)
            else:
                end = self._validated_open_point(open_mask, end_point, "end_point")
        except ValueError as exc:
            failure["error"] = str(exc)
            return failure

        distances, _ = bfs_distances(open_mask, start)
        end_key = (end[0], end[1])
        if end_key not in distances:
            failure["error"] = f"end_point {end} is not reachable from start_point {start}"
            return failure
        path_length = int(distances[end_key] + 1)

        open_cells = 0
        branch_points = 0
        dead_ends = 0
        for row, col in np.argwhere(open_mask):
            open_cells += 1
            degree = len(open_neighbors(open_mask, int(row), int(col)))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        weights = COMPLEXITY_WEIGHTS
        score = (
            weights["path_length"] * path_length
            + weights["branch_points"] * branch_points
            + weights["dead_ends"] * dead_ends
            + weights["open_cells"] * open_cells
        )
        score = round(float(score), 2)

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "open_cells": int(open_cells),
            "difficulty_level": self._difficulty(score),
            "shape": list(maze.shape),
            "start_point": start,
            "end_point": end,
        }

    @staticmethod
    def _validated_open_point(open_mask, point, name):
        """Check that a point is inside the maze and on a path cell."""
        coords = normalize_point(point, name)
        if not (0 <= coords[0] < open_mask.shape[0] and 0 <= coords[1] < open_mask.shape[1]):
            raise ValueError(f"{name} {coords} is out of bounds for maze of shape {open_mask.shape}")
        if not open_mask[coords[0], coords[1]]:
            raise ValueError(f"{name} {coords} is a wall (value 1)")
        return coords

    @staticmethod
    def _difficulty(score):
        """Map a complexity score onto a difficulty label."""
        for bound, label in DIFFICULTY_THRESHOLDS:
            if score < bound:
                return label
        return "expert"
