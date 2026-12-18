"""Command-line demonstration of the maze system."""

from __future__ import annotations

import os

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def run_demo(output_dir: str = "output") -> None:
    """Generate, validate, solve, save and analyse a sample maze."""
    generator = MazeGenerator(seed=42)
    generated = generator.generate("dfs", size=21)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return
    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {maze.shape} maze in {generated['generation_time']:.6f}s; "
          f"start={start}, end={end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} errors={validation['error_messages']}")

    solved = PathFinder().solve("astar", maze, start, end)
    print(f"A* found={solved['found_solution']} length={solved['path_length']} "
          f"explored={solved['explored_nodes_count']}")

    analyzer = PerformanceAnalyzer(iterations=2)
    report = analyzer.compare_algorithms(maze, start, end, ["bfs", "astar", "dfs"])
    for line in report.get("recommendations", []):
        print(f"- {line}")

    complexity = analyzer.evaluate_complexity(maze)
    print(f"Complexity: score={complexity['complexity_score']} "
          f"difficulty={complexity['difficulty_level']}")

    manager = DataManager()
    saved = manager.save_json(maze, os.path.join(output_dir, "demo_maze.json"))
    print(f"Saved: {saved['status']} ({saved['file_size']} bytes)")


if __name__ == "__main__":
    run_demo()
