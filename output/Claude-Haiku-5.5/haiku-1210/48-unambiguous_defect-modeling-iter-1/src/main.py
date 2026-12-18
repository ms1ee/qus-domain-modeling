"""Command-line demonstration of the maze generation and solving system."""

from __future__ import annotations

import os

from config import Config
from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer


def run_demo(output_dir: str = "output") -> None:
    """Generate, validate, solve, analyse and save a maze."""
    config = Config()
    generator = MazeGenerator(config=config, seed=42)
    generated = generator.generate("dfs", 21)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return
    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {maze.shape} maze in {generated['generation_time']:.6f} s; "
          f"start={start}, end={end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} errors={validation['errors']}")

    finder = PathFinder()
    for algorithm in ("dfs", "bfs", "astar"):
        outcome = finder.solve(algorithm, maze, start, end)
        print(f"{algorithm.upper():5s} found={outcome['found_solution']} "
              f"length={outcome['path_length']} explored={outcome['explored_nodes_count']} "
              f"time={outcome['search_time']:.6f}s error={outcome['error']}")

    report = PerformanceAnalyzer(config=config).compare_algorithms(maze, start, end, None, 2)
    for line in report["recommendations"]:
        print(" -", line)

    complexity = ComplexityEvaluator(config).evaluate(maze)
    print(f"Complexity score={complexity['complexity_score']} "
          f"difficulty={complexity['difficulty_level']}")

    os.makedirs(output_dir, exist_ok=True)
    saved = DataManager(config=config).save_maze(
        maze, os.path.join(output_dir, "demo_maze.npy"),
        {"generation_algorithm": "dfs", "size": list(maze.shape)},
    )
    print(f"Saved: {saved['success']} {saved['path'] or saved['error']}")


if __name__ == "__main__":
    run_demo()
