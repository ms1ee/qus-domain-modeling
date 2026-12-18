"""Command-line demonstration of maze generation, solving and analysis."""

from __future__ import annotations

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def run_demo(size=(21, 31), seed=42) -> None:
    """Generate a maze, solve it with every algorithm and print a report."""
    generator = MazeGenerator(seed=seed)
    for algorithm in ("dfs", "prim"):
        generated = generator.generate(algorithm, size, [0, 0])
        if not generated["success"]:
            print(f"Generation failed: {generated['error']}")
            continue
        maze = generated["maze_matrix"]
        start = generated["start_point"]
        end = generated["end_point"]
        validation = MazeValidator().validate(maze, start, end)
        print(f"[{algorithm.upper()}] generated in {generated['generation_time']:.4f}s, "
              f"valid={validation['valid']}")

        finder = PathFinder()
        for solver in ("dfs", "bfs", "astar"):
            res = finder.solve(solver, maze, start, end)
            if res["error"]:
                print(f"  {solver.upper()} error: {res['error']}")
            else:
                print(f"  {solver.upper()}: found={res['found_solution']} "
                      f"length={res['path_length']} explored={res['explored_nodes_count']}")

    maze = generator.generate("dfs", size)["maze_matrix"]
    report = PerformanceAnalyzer().compare_algorithms(maze, [0, 0], [size[0] - 1, size[1] - 1])
    print(report["report"])
    for rec in report["recommendations"]:
        print(" -", rec)


if __name__ == "__main__":
    run_demo()
