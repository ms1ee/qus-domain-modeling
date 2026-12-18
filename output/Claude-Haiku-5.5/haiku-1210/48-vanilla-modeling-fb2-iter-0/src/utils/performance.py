"""Algorithm performance comparison and maze complexity evaluation."""

import statistics

import numpy as np

from algorithms.common import (
    bfs_distance_map,
    check_point,
    ensure_maze_array,
    open_neighbors,
)
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "DFS: O(V) memory for the explicit stack and parent map; low memory, "
           "but the path found is not necessarily shortest.",
    "bfs": "BFS: O(V) memory for the queue frontier and parent map; the frontier "
           "can grow large in open mazes.",
    "astar": "A*: O(V) memory for the open set (priority queue) and g-scores; "
             "each heap operation costs O(log V).",
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on a maze and recommends one."""

    SUPPORTED = ("dfs", "bfs", "astar")

    def __init__(self, iterations=3, algorithms=None):
        self.iterations = iterations
        self.algorithms = list(algorithms) if algorithms is not None else list(self.SUPPORTED)

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            raise ValueError("algorithms must be a non-empty list")
        result = []
        for algo in algorithms:
            if not isinstance(algo, str):
                raise TypeError(f"algorithm names must be strings, got {type(algo).__name__}")
            key = algo.strip().lower()
            if key not in PerformanceAnalyzer.SUPPORTED:
                raise ValueError(
                    f"unsupported algorithm '{algo}'; choose from {', '.join(PerformanceAnalyzer.SUPPORTED)}"
                )
            if key not in result:
                result.append(key)
        return result

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=None):
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with success, error, time_statistics, explored_node_comparison,
            path_length_comparison, space_complexity, recommendations, details.
        """
        report = {
            "success": False,
            "error": None,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "space_complexity": "",
            "recommendations": [],
            "details": {},
        }
        try:
            algos = self._normalize_algorithms(
                algorithms if algorithms is not None else self.algorithms
            )
            iters = iterations if iterations is not None else self.iterations
            if isinstance(iters, bool) or not isinstance(iters, (int, np.integer)) or iters < 1:
                raise ValueError("iterations must be a positive integer")
            maze = ensure_maze_array(maze_matrix)
            start = check_point(maze, start_point, "start_point")
            end = check_point(maze, end_point, "end_point")

            finder = PathFinder()
            details = {}
            for algo in algos:
                times, explored, lengths = [], [], []
                found_all = True
                path = []
                for _ in range(int(iters)):
                    res = finder.solve(algo, maze, start, end)
                    if res["error"]:
                        raise ValueError(res["error"])
                    times.append(res["search_time"])
                    explored.append(res["explored_nodes_count"])
                    lengths.append(res["path_length"])
                    found_all = found_all and res["found_solution"]
                    path = res["path"]
                details[algo] = {
                    "found_solution": found_all,
                    "path": path,
                    "path_length": lengths[-1],
                    "explored_nodes_count": statistics.mean(explored),
                    "time_statistics": {
                        "mean": statistics.mean(times),
                        "min": min(times),
                        "max": max(times),
                        "total": sum(times),
                        "iterations": int(iters),
                    },
                }

            report["details"] = details
            report["time_statistics"] = {a: d["time_statistics"] for a, d in details.items()}
            report["explored_node_comparison"] = {
                a: d["explored_nodes_count"] for a, d in details.items()
            }
            report["path_length_comparison"] = {a: d["path_length"] for a, d in details.items()}
            report["space_complexity"] = "\n".join(SPACE_COMPLEXITY[a] for a in algos)
            report["recommendations"] = self._build_recommendations(details)
            report["success"] = True
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
        return report

    @staticmethod
    def _build_recommendations(details):
        recs = []
        found = {a: d for a, d in details.items() if d["found_solution"]}
        if not found:
            recs.append(
                "No compared algorithm found a path; check that the maze is connected "
                "and that the endpoints are open cells."
            )
            return recs

        min_len = min(d["path_length"] for d in found.values())
        shortest = [a for a, d in found.items() if d["path_length"] == min_len]
        recs.append(
            f"Shortest path length {min_len} was found by {', '.join(shortest)}. "
            "BFS and A* guarantee the shortest path; prefer them when optimality matters."
        )

        if "dfs" in found and found["dfs"]["path_length"] > min_len:
            extra = found["dfs"]["path_length"] - min_len
            recs.append(
                f"DFS path is {extra} cells longer than optimal; use DFS when any valid "
                "path is acceptable and memory is tight."
            )

        if "bfs" in found and "astar" in found:
            b = found["bfs"]["explored_nodes_count"]
            a = found["astar"]["explored_nodes_count"]
            if b > 0:
                ratio = a / b
                if ratio <= 0.8:
                    recs.append(
                        f"A* explored {ratio:.0%} of the nodes BFS explored; A* is recommended "
                        "for large or complex mazes."
                    )
                else:
                    recs.append(
                        f"On this maze A* explored {ratio:.0%} of the nodes BFS explored; "
                        "both are efficient here, BFS is simpler for small or open mazes."
                    )

        fastest = min(found, key=lambda a: found[a]["time_statistics"]["mean"])
        fastest_ms = found[fastest]["time_statistics"]["mean"] * 1000.0
        recs.append(f"Fastest on average in this test: {fastest} ({fastest_ms:.3f} ms).")

        fewest = min(found, key=lambda a: found[a]["explored_nodes_count"])
        recs.append(
            f"Fewest nodes explored: {fewest} "
            f"({found[fewest]['explored_nodes_count']:.1f} nodes on average)."
        )
        return recs


class ComplexityEvaluator:
    """Evaluates the structural complexity of a maze."""

    def __init__(self, maze_size=None):
        self.maze_size = maze_size

    @staticmethod
    def _difficulty(score):
        if score < 30:
            return "Easy"
        if score < 60:
            return "Medium"
        if score < 100:
            return "Hard"
        return "Expert"

    def evaluate(self, maze_matrix):
        """Compute complexity score and statistics for a maze.

        Score = 0.5*path_length + 0.3*branch_points + 0.2*dead_ends + 0.05*open_cells.

        Returns:
            dict with success, error, complexity_score, path_length,
            branch_points, dead_ends, difficulty_level.
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
        }
        try:
            maze = ensure_maze_array(maze_matrix)
            self.maze_size = int(max(maze.shape))
            open_cells = [
                (int(r), int(c)) for r, c in zip(*np.nonzero(maze == 0))
            ]
            if not open_cells:
                raise ValueError("maze has no open path cells")

            start = open_cells[0]
            dist = bfs_distance_map(maze, start)
            far_idx = int(np.argmax(dist))
            path_length = int(dist.max()) + 1

            branch_points = 0
            dead_ends = 0
            for cell in open_cells:
                degree = len(open_neighbors(maze, cell))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            score = (
                0.5 * path_length
                + 0.3 * branch_points
                + 0.2 * dead_ends
                + 0.05 * len(open_cells)
            )
            report.update(
                success=True,
                complexity_score=round(score, 2),
                path_length=path_length,
                branch_points=branch_points,
                dead_ends=dead_ends,
                difficulty_level=self._difficulty(score),
                farthest_cell=list(np.unravel_index(far_idx, dist.shape)),
            )
            report["farthest_cell"] = [int(v) for v in report["farthest_cell"]]
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
        return report
