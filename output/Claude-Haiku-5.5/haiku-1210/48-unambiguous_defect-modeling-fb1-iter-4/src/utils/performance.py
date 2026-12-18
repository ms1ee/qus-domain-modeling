"""Performance comparison and maze complexity evaluation."""

from __future__ import annotations

from algorithms.common import PATH, bfs_distances, open_neighbors, parse_point, prepare_search, to_grid
from path_finder import PathFinder

DEFAULT_ALGORITHMS = ["dfs", "bfs", "astar"]
DISPLAY_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}


def _display(key: str) -> str:
    return DISPLAY_NAMES.get(key, str(key).upper())


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on a maze over several iterations."""

    def __init__(self, iterations: int = 3) -> None:
        self.iterations = iterations

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=None,
    ) -> dict:
        """Run each algorithm repeatedly and build a comparison report.

        Returns keys: success, statistics (list of dicts), comparison (dict),
        recommendations (list[str]), error.
        Algorithm names in the recommendations use the display names DFS, BFS and A*.
        """
        iterations = self.iterations if iterations is None else iterations
        if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
            return self._error("iterations must be a positive integer")
        algorithms = list(algorithms) if algorithms else list(DEFAULT_ALGORITHMS)

        _, _, _, errors = prepare_search(maze_matrix, start_point, end_point)
        if errors:
            return self._error("; ".join(errors))

        finder = PathFinder()
        statistics = []
        for algorithm in algorithms:
            key = finder.normalize_name(algorithm)
            if key is None:
                return self._error(f"Unsupported algorithm '{algorithm}'")
            times, nodes = [], []
            found = False
            path_length = 0
            for _ in range(iterations):
                run = finder.solve(key, maze_matrix, start_point, end_point)
                if run["error"] and not run["found_solution"] and run["explored_nodes_count"] == 0:
                    return self._error(run["error"])
                times.append(run["search_time"])
                nodes.append(run["explored_nodes_count"])
                found = run["found_solution"]
                path_length = run["path_length"]
            statistics.append({
                "algorithm": key,
                "display_name": _display(key),
                "found_solution": bool(found),
                "average_search_time": sum(times) / len(times),
                "average_nodes_explored": sum(nodes) / len(nodes),
                "path_length": int(path_length),
                "iterations": iterations,
            })

        found_stats = [s for s in statistics if s["found_solution"]]
        comparison: dict = {}
        if not found_stats:
            recommendations = ["No algorithm found a path between start and end; "
                               "check the maze connectivity."]
        else:
            fastest = min(found_stats, key=lambda s: s["average_search_time"])
            fewest = min(found_stats, key=lambda s: s["average_nodes_explored"])
            shortest = min(found_stats, key=lambda s: s["path_length"])
            recommended = min(found_stats, key=lambda s: (s["path_length"],
                                                          s["average_nodes_explored"],
                                                          s["average_search_time"]))
            comparison = {
                "fastest": fastest["display_name"],
                "fewest_nodes": fewest["display_name"],
                "shortest_path": shortest["display_name"],
                "recommended": recommended["display_name"],
            }
            recommendations = [
                f"Fastest search: {fastest['display_name']} "
                f"({fastest['average_search_time']:.6f} s on average).",
                f"Fewest nodes explored: {fewest['display_name']} "
                f"({fewest['average_nodes_explored']:.1f} nodes on average).",
                f"Shortest path: {shortest['display_name']} (length {shortest['path_length']}).",
                f"Recommended algorithm: {recommended['display_name']} "
                f"(path length {recommended['path_length']}, "
                f"{recommended['average_nodes_explored']:.1f} nodes explored).",
            ]
            names = {s["algorithm"] for s in found_stats}
            if {"astar", "bfs"} <= names:
                astar = next(s for s in found_stats if s["algorithm"] == "astar")
                bfs = next(s for s in found_stats if s["algorithm"] == "bfs")
                if astar["path_length"] == bfs["path_length"] and bfs["average_nodes_explored"] > 0:
                    ratio = astar["average_nodes_explored"] / bfs["average_nodes_explored"]
                    recommendations.append(
                        f"A* found an optimal path of the same length as BFS while exploring "
                        f"{ratio * 100:.0f}% of BFS's nodes."
                    )
            if "dfs" in names and shortest["algorithm"] != "dfs":
                dfs = next(s for s in found_stats if s["algorithm"] == "dfs")
                if dfs["path_length"] > shortest["path_length"]:
                    recommendations.append(
                        "DFS paths may be longer than optimal; prefer it only for "
                        "single-path or low-memory scenarios."
                    )

        return {
            "success": True,
            "statistics": statistics,
            "comparison": comparison,
            "recommendations": recommendations,
            "error": None,
        }

    @staticmethod
    def _error(message: str) -> dict:
        return {
            "success": False,
            "statistics": [],
            "comparison": {},
            "recommendations": [],
            "error": message,
        }


class ComplexityEvaluator:
    """Computes structural statistics and a complexity score for a maze.

    Score = open_cells / 10 + 0.5 * path_length + 0.2 * (branch_points + dead_ends),
    so larger and more intricate mazes receive higher scores.
    """

    scoring_method = "open_cells/10 + 0.5*path_length + 0.2*(branch_points+dead_ends)"

    def evaluate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        grid, errors = to_grid(maze_matrix)
        if errors:
            return self._error("; ".join(errors))

        start = end = None
        if start_point is not None:
            start, errs = parse_point(start_point, grid.shape, "start_point")
            if errs:
                return self._error("; ".join(errs))
        if end_point is not None:
            end, errs = parse_point(end_point, grid.shape, "end_point")
            if errs:
                return self._error("; ".join(errs))

        open_positions = [(int(r), int(c)) for r, c in zip(*(grid == PATH).nonzero())]
        if not open_positions:
            return self._error("maze contains no open path cells")

        open_cells = len(open_positions)
        branch_points = 0
        dead_ends = 0
        for node in open_positions:
            degree = sum(1 for _ in open_neighbors(grid, node))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        path_length = self._path_length(grid, open_positions, start, end)
        score = open_cells / 10.0 + 0.5 * path_length + 0.2 * (branch_points + dead_ends)
        difficulty = self._difficulty(score)
        return {
            "success": True,
            "complexity_score": round(score, 2),
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "difficulty_level": difficulty,
            "statistics": {
                "open_cells": open_cells,
                "shape": [int(grid.shape[0]), int(grid.shape[1])],
                "path_length": int(path_length),
                "branch_points": int(branch_points),
                "dead_ends": int(dead_ends),
            },
            "error": None,
        }

    @staticmethod
    def _path_length(grid, open_positions, start, end) -> int:
        """Solution length in cells. Uses start/end if given, otherwise the
        longest shortest path found by a double BFS sweep."""
        if start is not None and end is not None:
            distances = bfs_distances(grid, start)
            return distances[end] + 1 if end in distances else 0
        seed = start if start is not None else open_positions[0]
        distances = bfs_distances(grid, seed)
        far = max(distances, key=distances.get)
        second = bfs_distances(grid, far)
        return max(second.values()) + 1

    @staticmethod
    def _difficulty(score: float) -> str:
        if score < 20:
            return "Easy"
        if score < 50:
            return "Medium"
        if score < 100:
            return "Hard"
        return "Expert"

    @staticmethod
    def _error(message: str) -> dict:
        return {
            "success": False,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "statistics": {},
            "error": message,
        }
