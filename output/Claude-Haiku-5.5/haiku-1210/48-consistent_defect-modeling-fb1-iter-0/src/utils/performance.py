"""Performance analysis: algorithm comparison and maze complexity evaluation."""

from __future__ import annotations

import statistics
from typing import Dict, List, Optional

import numpy as np

from algorithms.common import bfs_distances, parse_point, validate_maze_array
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")
    DIFFICULTY_THRESHOLDS = ((10.0, "Easy"), (20.0, "Medium"), (30.0, "Hard"))

    ALGORITHM_CHARACTERISTICS = {
        "dfs": (
            "DFS uses the least memory and suits single-path scenarios, but the path it "
            "finds is not guaranteed to be the shortest."
        ),
        "bfs": (
            "BFS guarantees the shortest path, so it is suitable for multi-path mazes "
            "where the shortest route matters."
        ),
        "astar": (
            "A* guarantees an optimal path while using a heuristic to explore fewer nodes, "
            "so it is best for larger or complex mazes."
        ),
    }

    def __init__(self, iterations: int = 5) -> None:
        self.iterations = iterations
        self.space_complexity = ""

    @staticmethod
    def _error(message: str) -> dict:
        return {"success": False, "error": message}

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=None,
    ) -> dict:
        """Run each algorithm several times and build a comparison report.

        Returns keys: success, error, iterations, time_statistics,
        explored_node_comparison, path_length_comparison, found_solution,
        space_complexity, recommendations.
        """
        algs = list(algorithms) if algorithms is not None else list(self.DEFAULT_ALGORITHMS)
        iters = self.iterations if iterations is None else iterations
        if isinstance(iters, bool) or not isinstance(iters, int) or iters < 1:
            return self._error("iterations must be a positive integer")
        if len(algs) < 2:
            return self._error("at least two algorithms are required for comparison")
        normalized = [str(a).lower() for a in algs]
        unknown = [a for a in normalized if a not in PathFinder.SOLVERS]
        if unknown:
            return self._error(f"unsupported algorithms: {unknown}")

        finder = PathFinder()
        times: Dict[str, dict] = {}
        explored: Dict[str, int] = {}
        lengths: Dict[str, int] = {}
        found: Dict[str, bool] = {}
        space: Dict[str, str] = {}

        for alg in normalized:
            samples: List[float] = []
            last: Optional[dict] = None
            for _ in range(iters):
                res = finder.solve(alg, maze_matrix, start_point, end_point)
                if res["error"]:
                    return self._error(f"{alg}: {res['error']}")
                samples.append(res["search_time"])
                last = res
            times[alg] = {
                "mean": statistics.fmean(samples),
                "median": statistics.median(samples),
                "min": min(samples),
                "max": max(samples),
                "stdev": statistics.stdev(samples) if len(samples) > 1 else 0.0,
            }
            explored[alg] = last["explored_nodes_count"]
            lengths[alg] = last["path_length"]
            found[alg] = last["found_solution"]
            space[alg] = PathFinder.SOLVERS[alg].SPACE_COMPLEXITY

        self.space_complexity = "; ".join(f"{a}: {space[a]}" for a in normalized)
        recommendations = self._recommendations(normalized, times, explored, lengths, found)
        return {
            "success": True,
            "error": None,
            "iterations": iters,
            "time_statistics": times,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "space_complexity": space,
            "recommendations": recommendations,
        }

    def _recommendations(self, algs, times, explored, lengths, found) -> List[str]:
        recs: List[str] = []
        solved = [a for a in algs if found[a]]
        if not solved:
            return [
                "No algorithm found a path between the given start and end points; "
                "check that the end point is reachable from the start point."
            ]

        # Characteristic-based guidance for every compared algorithm.
        for alg in algs:
            text = self.ALGORITHM_CHARACTERISTICS.get(alg)
            if text:
                recs.append(f"{alg.upper()}: {text}")

        fastest = min(solved, key=lambda a: times[a]["mean"])
        recs.append(
            f"{fastest.upper()} had the lowest mean search time "
            f"({times[fastest]['mean']:.6f} s); prefer it when response time matters most."
        )

        fewest = min(solved, key=lambda a: explored[a])
        recs.append(
            f"{fewest.upper()} explored the fewest nodes ({explored[fewest]}); "
            f"it is the most economical choice for search effort."
        )

        shortest = min(lengths[a] for a in solved)
        optimal = [a for a in solved if lengths[a] == shortest]
        optimal_optimal = [a for a in optimal if a in ("bfs", "astar")]
        if optimal_optimal:
            names = ", ".join(a.upper() for a in optimal_optimal)
            recs.append(
                f"{names} returned the shortest path (length {shortest}) on this maze."
            )

        if "dfs" in solved and lengths["dfs"] > shortest:
            recs.append(
                f"DFS returned a path of length {lengths['dfs']}, longer than the shortest "
                f"length {shortest}; use DFS only when any valid route is acceptable and "
                f"memory is constrained."
            )

        if "astar" in solved and "bfs" in solved and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio <= 0.8:
                recs.append(
                    f"A* expanded {ratio * 100:.1f}% of the nodes BFS explored "
                    f"({explored['astar']} vs {explored['bfs']}) while keeping the optimal "
                    f"path length; A* is preferred for larger or more complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of BFS's nodes on this maze; the heuristic "
                    f"saves little here, so BFS is an equally reasonable choice for small, "
                    f"simple mazes."
                )
        return recs

    @staticmethod
    def _diameter(maze: np.ndarray, start) -> int:
        """Longest shortest-path distance in the start's connected region (double BFS)."""
        first = bfs_distances(maze, start)
        far = max(first, key=first.get)
        second = bfs_distances(maze, far)
        return int(max(second.values()))

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Evaluate maze complexity.

        complexity_score = 100 * maze_diameter / (rows * cols), where the diameter is
        the longest shortest path inside the maze (found by double BFS), so the score
        does not depend on a single start cell. path_length is the start-to-end
        shortest path (number of steps). Branch points and dead ends are reported in
        the statistics but are not part of the score.
        Returns keys: success, error, complexity_score, path_length, branch_points,
        dead_ends, difficulty_level, start_point, end_point, maze_size.
        """
        try:
            maze = validate_maze_array(maze_matrix)
            rows, cols = maze.shape
            open_positions = np.argwhere(maze == 0)
            if open_positions.size == 0:
                raise ValueError("maze has no path cells")
            if start_point is None:
                start = tuple(int(v) for v in open_positions[0])
            else:
                start = parse_point(start_point, rows, cols, "start_point")
            if maze[start] != 0:
                raise ValueError(f"start_point {list(start)} is a wall")
            distances = bfs_distances(maze, start)
            if end_point is None:
                end = max(distances, key=distances.get)
            else:
                end = parse_point(end_point, rows, cols, "end_point")
                if end not in distances:
                    raise ValueError(
                        f"end_point {list(end)} is not reachable from start_point {list(start)}"
                    )
            path_length = distances[end]
            diameter = self._diameter(maze, start)

            branch_points = 0
            dead_ends = 0
            for pos in open_positions.tolist():
                r, c = pos
                degree = 0
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
                        degree += 1
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            score = round(100.0 * diameter / (rows * cols), 2)
            return {
                "success": True,
                "error": None,
                "complexity_score": score,
                "path_length": int(path_length),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "difficulty_level": self._difficulty(score),
                "start_point": list(start),
                "end_point": list(end),
                "maze_size": [rows, cols],
            }
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_points": 0,
                "dead_ends": 0,
                "difficulty_level": "Unknown",
            }

    def _difficulty(self, score: float) -> str:
        for threshold, label in self.DIFFICULTY_THRESHOLDS:
            if score < threshold:
                return label
        return "Expert"
