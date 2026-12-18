"""Command-line demonstration of the maze generation and solving system."""
from __future__ import annotations

import os

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def main() -> None:
    generator = MazeGenerator(seed=2024)
    generated = generator.generate("prim", 21, [0, 0])
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return

    maze = generated["maze_matrix"]
    start = generated["start_point"]
    end = generated["end_point"]
    print(f"Generated {generated['shape']} maze in {generated['generation_time']:.6f}s")
    print(f"Start: {start}  End: {end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: {validation['message']}")

    finder = PathFinder()
    for algorithm in ("dfs", "bfs", "astar"):
        res = finder.solve(algorithm, maze, start, end)
        print(
            f"{algorithm.upper():<6} found={res['found_solution']} "
            f"explored={res['explored_nodes_count']} length={res['path_length']} "
            f"time={res['search_time']:.6f}s"
        )

    analyzer = PerformanceAnalyzer()
    report = analyzer.compare_algorithms(maze, start, end, iterations=3)
    if report["success"]:
        print(report["report"])
        for rec in report["recommendations"]:
            print(f"- {rec}")
    else:
        print(f"Comparison failed: {report['error']}")

    complexity = analyzer.evaluate_complexity(maze, start, end)
    if complexity["success"]:
        print(
            f"Complexity score: {complexity['complexity_score']} "
            f"({complexity['difficulty_level']})"
        )

    manager = DataManager()
    output = os.path.join("demo_output", "demo_maze.npy")
    saved = manager.save_maze(maze, output, {"algorithm": "prim", "start_point": start, "end_point": end})
    if saved["success"]:
        print(f"Saved maze to {saved['path']} ({saved['file_size_bytes']} bytes)")
        loaded = manager.load_maze(output)
        print(f"Load status: {loaded['load_status']}")
    else:
        print(f"Save failed: {saved['error']}")


if __name__ == "__main__":
    main()
